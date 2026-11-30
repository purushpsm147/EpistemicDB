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

from . import manifest as M
from .engine import Engine, _canon


class OracleDisagreement(Exception):
    pass


def run_policies(m, world, selection=None):
    """selection: optional iterable of (pid, cfg_index). Returns (records, extra_cu by run key)."""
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
    return records, extra


def build_queries(records):
    qs, seen = [], set()
    for r in records:
        for tag, t in (("s", r["t_serve"]), ("u", r["t_use"])):
            key = (r["item_id"], t, r["principal"])
            if key in seen:
                continue
            seen.add(key)
            qs.append({"qid": f"{r['item_id']}|{t}|{r['principal']}", "item_id": r["item_id"], "t": t,
                       "principal": r["principal"]})
    return qs


def run_oracles(world, queries, workdir=None):
    """Spawn A and B as isolated processes; return the agreed answer map."""
    wd = workdir or tempfile.mkdtemp(prefix="e001a_oracle_")
    wpath, qpath = os.path.join(wd, "world.pkl"), os.path.join(wd, "queries.json")
    with open(wpath, "wb") as fh:
        pickle.dump(world, fh, protocol=4)
    with open(qpath, "w") as fh:
        json.dump(queries, fh)
    outs = {}
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for which in ("A", "B"):
        op = os.path.join(wd, f"oracle_{which}.json")
        subprocess.run([sys.executable, "-s", "-m", "e001a.oracle_proc", which, wpath, qpath, op],
                       check=True, env=env, cwd=env["PYTHONPATH"])
        with open(op) as fh:
            outs[which] = json.load(fh)
    a, b = outs["A"], outs["B"]
    bad = [k for k in a if _canon(a[k]) != _canon(b.get(k))]
    if bad or set(a) != set(b):
        raise OracleDisagreement(f"{len(bad)} disagreements, e.g. {bad[:3]}")
    return a


def classify(records, oracle):
    """Attach outcome 1-6 and flags U/T/X to each record (protocol §9.1)."""
    for r in records:
        s = oracle[f"{r['item_id']}|{r['t_serve']}|{r['principal']}"]
        u = oracle[f"{r['item_id']}|{r['t_use']}|{r['principal']}"]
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
        a = agg.setdefault(k, {"R": 0, "o": [0] * 7, "U": 0, "T": 0, "X": 0, "served": 0, "cu": 0.0})
        a["R"] += 1
        a["o"][r["outcome"]] += 1
        a["U"] += int(r["flag_U"])
        a["T"] += int(r["flag_T"])
        a["X"] += int(r["flag_X"])
        a["served"] += int(r["action"].startswith("serve"))
        a["cu"] += r["cu_total"]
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
