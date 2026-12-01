"""P1 (prespecified, PLAN.md): cProfile hotspots on the BASELINE tree. Diagnostic only.
usage: python3 p1_hotspots.py HARNESS_DIR OUT_JSON"""
import cProfile, io, json, pstats, sys, resource
harness, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, harness)
from e001a import manifest as M, world as W, runner as R, oracle_a, oracle_b

m = M.load(M.DEFAULT_PATH)
RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}
res = {}


def prof(name, fn):
    pr = cProfile.Profile()
    pr.enable()
    v = fn()
    pr.disable()
    s = io.StringIO()
    st = pstats.Stats(pr, stream=s).sort_stats("cumulative")
    st.print_stats(25)
    res[name] = {"total_s": st.total_tt, "top25": s.getvalue().splitlines()[:60]}
    return v


w = prof("generate_P12", lambda: W.generate(m, "P12", "profile", 0, "profile-003R", rates=RATES))
recs, _ = prof("run_policies_P12_29cfg", lambda: R.run_policies(m, w))
for r in recs:
    pass
qs = R.build_queries(recs)
prof("oracle_a_full", lambda: oracle_a.evaluate(w, qs))
prof("oracle_b_full", lambda: oracle_b.evaluate(w, qs))
ru = resource.getrusage(resource.RUSAGE_SELF)
res["n_records"], res["n_queries"], res["self_cpu_s"] = len(recs), len(qs), ru.ru_utime + ru.ru_stime
with open(out, "w") as fh:
    json.dump(res, fh, indent=1)
print(json.dumps({k: v["total_s"] if isinstance(v, dict) else v for k, v in res.items()}))
