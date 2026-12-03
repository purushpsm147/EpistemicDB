"""P2 driver: baseline tree then optimized tree, one pass each; exact equivalence check.
usage: python3 p2_driver.py BASE_HARNESS OPT_HARNESS OUT_DIR"""
import json, os, subprocess, sys
base, opt, outd = sys.argv[1:4]
here = os.path.dirname(os.path.abspath(__file__))
r = {}
for name, h in (("baseline", base), ("optimized", opt)):
    o = os.path.join(outd, f"p2_{name}.json")
    p = subprocess.run([sys.executable, "-s", os.path.join(here, "p2_tree.py"), h, o], capture_output=True, text=True)
    r[name] = {"returncode": p.returncode, "stderr_tail": p.stderr[-2000:], "stdout": p.stdout[-2000:]}
    if p.returncode == 0:
        with open(o) as fh:
            r[name]["data"] = json.load(fh)
eq = {}
if all(r[n]["returncode"] == 0 for n in r):
    b, o = r["baseline"]["data"], r["optimized"]["data"]
    for cell in b["cells"]:
        for k in ("world_fingerprint", "records_digest", "answers_digest", "n_policy_evals", "n_queries", "gzip_bytes"):
            eq[f"{cell}.{k}"] = b["cells"][cell][k] == o["cells"][cell][k]
        if "pool_answers_digest" in o["cells"][cell]:
            eq[f"{cell}.pool_answers_digest"] = o["cells"][cell]["pool_answers_digest"] == b["cells"][cell]["answers_digest"]
    eq["freeze_sha256"] = b["freeze_sha256"] == o["freeze_sha256"]
r["equivalence"] = eq
r["all_equivalent"] = bool(eq) and all(eq.values())
with open(os.path.join(outd, "p2_summary.json"), "w") as fh:
    json.dump(r, fh, indent=1, sort_keys=True)
print(json.dumps({"all_equivalent": r["all_equivalent"], "rc": {n: r[n]["returncode"] for n in ("baseline", "optimized")}}))
