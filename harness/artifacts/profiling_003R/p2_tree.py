"""P2 per-tree measurement (prespecified in PLAN.md).
usage: python3 p2_tree.py HARNESS_DIR OUT_JSON"""
import hashlib, json, resource, sys, time
harness, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, harness)
from e001a import manifest as M, world as W, runner as R, budget as B, tuning
from e001a.rng import Rng

m = M.load(M.DEFAULT_PATH)
RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}


def selfcpu():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def kidcpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=list).encode()).hexdigest()


res = {"harness": harness, "cells": {}}
for cell in ("P05", "P12"):
    c = {}
    t0 = selfcpu()
    w = W.generate(m, cell, "profile", 0, "profile-003R", rates=RATES)
    c["gen_cpu_s"] = selfcpu() - t0
    c["world_fingerprint"] = W.world_fingerprint(w)
    t0 = selfcpu()
    recs, extra = R.run_policies(m, w)
    c["policy_cpu_s"] = selfcpu() - t0
    c["n_policy_evals"] = len(recs)
    c["records_digest"] = R.records_digest(recs)
    qs = R.build_queries(recs)
    c["n_queries"] = len(qs)
    k0 = kidcpu()
    R.run_oracles(w, qs[:1])
    c["oracle_fixed_oneshot_cpu_s"] = kidcpu() - k0          # 2 spawns + unpickle + 1 query
    st = {}
    k0 = kidcpu()
    ans = R.run_oracles(w, qs, stats=st)
    c["oracle_full_oneshot_cpu_s"] = kidcpu() - k0
    c["oracle_stats"] = st
    c["answers_digest"] = digest(ans)
    if hasattr(R, "OraclePool"):
        k0 = kidcpu()
        with R.OraclePool() as pool:
            R.run_oracles(w, qs[:1], pool=pool)
            a2 = R.run_oracles(w, qs, pool=pool)
        c["oracle_pool_1q_plus_full_cpu_s"] = kidcpu() - k0
        c["pool_answers_digest"] = digest(a2)
    t0 = selfcpu()
    gz = B.gzip_bytes(B.jsonl_bytes(recs))
    c["gzip_cpu_s"], c["gzip_bytes"] = selfcpu() - t0, len(gz)
    res["cells"][cell] = c
    del w, recs

# freeze analysis on synthetic aggregates (29 configs x 20 worlds, manifest resamples)
rng = Rng(2026)


def agg(scale):
    o = [0, rng.randint(200, 400), 0, rng.randint(100, 300), 0, rng.randint(0, 40), rng.randint(0, 3)]
    return {"R": sum(o), "o": o, "U": 0, "T": 0, "X": 0, "served": o[1] + o[3], "CA": o[1] + o[3],
            "cu": scale * (1000 + 200 * rng.random())}


dev = {}
for pid, ci, _ in M.policy_configs(m):
    scale = 0.5 + rng.random()
    dev[(pid, ci)] = {i: agg(scale) for i in range(20)}
t0 = selfcpu()
fz = tuning.freeze("P01", dev, m)
res["freeze_cpu_s"] = selfcpu() - t0
res["freeze_sha256"] = fz["sha256"]
res["self_cpu_total_s"], res["children_cpu_total_s"] = selfcpu(), kidcpu()
with open(out, "w") as fh:
    json.dump(res, fh, indent=1, sort_keys=True)
print(json.dumps({"freeze_cpu_s": res["freeze_cpu_s"], **{k: {kk: v[kk] for kk in ("gen_cpu_s", "policy_cpu_s", "oracle_full_oneshot_cpu_s")} for k, v in res["cells"].items()}}))
