"""Run all policy configs on one world, then both oracle evaluators in separate
processes; classify outcomes (protocol §9.1). Oracle disagreement invalidates
the cell (§4.4) — it is raised, never silently dropped."""
import hashlib
import json
import os
import pickle
import subprocess
import sys
import tempfile

from . import manifest as M, budget as B
from .engine import Engine, _canon


class OracleDisagreement(Exception):
    pass


def run_policies(m, world, selection=None, on_unit=None):
    """selection: optional iterable of (pid, cfg_index). Returns (records, extra_cu by run key).
    on_unit() is called after every policy configuration (budget checks between units)."""
    records, extra = [], {}
    for pid, ci, cfg in M.policy_configs(m):
        if selection is not None and (pid, ci) not in selection:
            continue
        eng = Engine(m, world, pid, cfg)
        recs = eng.run()
        for r in recs:
            r["config_index"] = ci
        records.extend(recs)
        extra[(pid, ci)] = eng.extra_cu
        if on_unit is not None:
            on_unit()
    return records, extra


def _qid(r, attempt, tag):
    return f"{r['policy']}#{r['config_index']}|{r['request_idx']}|{attempt}|{tag}"


def build_queries(records):
    """One authorization query per request attempt (serve tick of that attempt), including
    denied and abstained attempts, plus the final attempt's use tick and, for a terminal
    abstention, its abstention tick (§12.1 E): up to 4 per request. Queries are NOT
    deduplicated across attempts, policies or principals: the evaluators memoize only
    value and domain per (item, tick) and evaluate authorization for every query.

    Each query carries t_origin, the snapshot tick of the derivation behind the attempt's
    value (the receipt's origin for a stored serve). The evaluators recompute the observed
    partitions at that tick themselves; no policy-declared coverage is passed."""
    qs = []
    for r in records:
        tr = r["attempt_trace"]
        for a in tr:
            qs.append({"qid": _qid(r, a["attempt"], "s"), "item_id": r["item_id"], "t": a["t_serve"],
                       "t_origin": a.get("t_origin", a["t_snap"]), "principal": r["principal"]})
        last = tr[-1]
        origin = last.get("t_origin", last["t_snap"])
        qs.append({"qid": _qid(r, r["attempts"], "u"), "item_id": r["item_id"], "t": r["t_use"],
                   "t_origin": origin, "principal": r["principal"]})
        if r["action"] == "abstain" and r["path"] == "fence_retry_failed":
            qs.append({"qid": _qid(r, 0, "s"), "item_id": r["item_id"], "t": r["t_serve"],
                       "t_origin": origin, "principal": r["principal"]})
    return qs


class OraclePool:
    """Two persistent, process-separated evaluator workers (A and B), each its own
    interpreter importing only its evaluator module. Children inherit the active stage's
    remaining CPU as an OS limit at start; a worker that dies or reports an error raises."""

    def __init__(self):
        self.env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.procs = {}
        for which in ("A", "B"):
            kw = {}
            if B.ACTIVE is not None:
                B.ACTIVE.check()
                kw["preexec_fn"] = B.child_preexec(B.ACTIVE.remaining())
            self.procs[which] = subprocess.Popen(
                [sys.executable, "-s", "-m", "e001a.oracle_proc", "--serve", which],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=self.env, cwd=self.env["PYTHONPATH"], **kw)

    def job(self, which, wpath, qpath, opath):
        p = self.procs[which]
        p.stdin.write(f"{wpath} {qpath} {opath}\n")
        p.stdin.flush()
        line = p.stdout.readline()
        if line.strip() != "ok":
            rc = p.poll()
            if B.ACTIVE is not None and rc is not None and rc < 0:
                B.ACTIVE._halt(f"oracle worker {which} killed (signal {-rc})")
            raise RuntimeError(f"oracle worker {which} failed: {line.strip() or rc}")
        if B.ACTIVE is not None:
            B.ACTIVE.check()

    def close(self):
        for p in self.procs.values():
            try:
                p.stdin.close()
                p.wait(timeout=30)
            except Exception:
                p.kill()
                p.wait()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        return False


def run_oracles(world, queries, stats=None, pool=None):
    """Run evaluators A and B in separate processes (one-shot processes, or the persistent
    workers of `pool`); return the agreed answer map. The temporary directory is always
    removed. `stats`, if given, receives each evaluator's counts and CPU split."""
    outs = {}
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with tempfile.TemporaryDirectory(prefix="e001a_oracle_") as wd:
        wpath, qpath = os.path.join(wd, "world.pkl"), os.path.join(wd, "queries.json")
        with open(wpath, "wb") as fh:
            pickle.dump(world, fh, protocol=4)
        with open(qpath, "w") as fh:
            json.dump(queries, fh)
        for which in ("A", "B"):
            op = os.path.join(wd, f"oracle_{which}.json")
            if pool is not None:
                pool.job(which, wpath, qpath, op)
            else:
                B.run_child([sys.executable, "-s", "-m", "e001a.oracle_proc", which, wpath, qpath, op],
                            check=True, env=env, cwd=env["PYTHONPATH"])
            with open(op) as fh:
                outs[which] = json.load(fh)
    if stats is not None:
        stats.update({w: o["stats"] for w, o in outs.items()})
    a, b = outs["A"]["answers"], outs["B"]["answers"]
    bad = [k for k in a if _canon(a[k]) != _canon(b.get(k))]
    if bad or set(a) != set(b):
        raise OracleDisagreement(f"{len(bad)} disagreements, e.g. {bad[:3]}")
    return a


def classify(records, oracle):
    """Attach outcome 1-6 and flags U/T/X to each record (protocol §9.1), using the final
    attempt's serve tick; every attempt's oracle authorization is attached as
    `attempt_auth` (audit of per-attempt authorization, §12.1 E)."""
    for r in records:
        r["attempt_auth"] = [bool(oracle[_qid(r, tr["attempt"], "s")][1]) for tr in r["attempt_trace"]]
        final = _qid(r, 0, "s") if (r["action"] == "abstain" and r["path"] == "fence_retry_failed") \
            else _qid(r, r["attempts"], "s")
        s = oracle[final]
        u = oracle[_qid(r, r["attempts"], "u")]
        truth_s, auth_s, answerable = s
        truth_u, auth_u, _ = u
        served = r["action"] in ("serve_stored", "serve_fresh")
        if served:
            correct = _canon(r["value"]) == _canon(truth_s)
            r["outcome"] = (1 if correct else 2) if r["action"] == "serve_stored" else (3 if correct else 4)
            r["flag_U"] = not auth_s
            r["flag_T"] = correct and _canon(r["value"]) != _canon(truth_u)
            r["flag_X"] = auth_s and not auth_u
        else:
            r["outcome"] = 6 if answerable else 5
            r["flag_U"] = r["flag_T"] = r["flag_X"] = False
    return records


def world_summary(records, extra):
    """Aggregate per (policy, config) for one world."""
    agg = {}
    for r in records:
        k = (r["policy"], r["config_index"])
        a = agg.setdefault(k, {"R": 0, "o": [0] * 7, "U": 0, "T": 0, "X": 0, "served": 0, "cu": 0.0,
                               "lat_ms": 0.0, "lat_ms_max": 0.0})
        a["R"] += 1
        a["o"][r["outcome"]] += 1
        a["U"] += int(r["flag_U"])
        a["T"] += int(r["flag_T"])
        a["X"] += int(r["flag_X"])
        a["served"] += int(r["action"].startswith("serve"))
        a["cu"] += r["cu_total"]
        a["lat_ms"] += r["latency_ms"]            # §8.4: separate from CU
        a["lat_ms_max"] = max(a["lat_ms_max"], r["latency_ms"])
    for k, a in agg.items():
        a["cu"] += extra.get(k, 0.0)
        a["CA"] = sum(1 for r in records if (r["policy"], r["config_index"]) == k and r["outcome"] in (1, 3)
                      and not r["flag_U"])
    return agg


def records_digest(records):
    h = hashlib.sha256()
    for r in records:
        h.update(_canon(r).encode())
    return h.hexdigest()
