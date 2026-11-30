"""Command line (protocol §13). Every command that executes manifest-seeded
worlds checks e001a.gates first; held-out execution additionally requires a
locally supplied owner salt verified against the manifest commitment.

  python -m e001a.cli validate
  python -m e001a.cli verify-salt --salt-file PATH        # owner-side, offline; never prints the salt
  python -m e001a.cli smoke                               # Stage A (gated)
  python -m e001a.cli calibrate --cell P01                # Stage B (gated)
  python -m e001a.cli dev-run --cell P01 --index 0        # Stage C (gated)
"""
import argparse
import gzip
import json
import os
import resource
import sys
import time

from . import manifest as M, gates, seeds as S
from .world import generate, world_fingerprint
from . import runner as R


def _cpu():
    ru = resource.getrusage(resource.RUSAGE_SELF)
    rc = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ru.ru_utime + ru.ru_stime + rc.ru_utime + rc.ru_stime


def cmd_validate(a, m):
    errs = M.check(m)
    print(json.dumps({"manifest_sha256": m["_sha256"], "errors": errs, "calibrated": M.calibrated(m)}, indent=1))
    return 1 if errs else 0


def cmd_verify_salt(a, m):
    with open(a.salt_file, "rb") as fh:
        raw = fh.read()
    S.verify_heldout_salt(raw, m["seeds"]["heldout"]["salt_sha256"])
    print("salt matches commitment")    # never echo the salt
    return 0


def cmd_smoke(a, m):
    gates.require("A_pilot_smoke", m["_sha256"])
    from .smoke import run_smoke
    t0 = _cpu()
    res = run_smoke(m)
    res["cpu_seconds"] = _cpu() - t0
    print(json.dumps(res, indent=1, default=str))
    return 0 if all(v is True for k, v in res["checks"].items()) else 1


def cmd_calibrate(a, m):
    gates.require("B_calibration", m["_sha256"])
    from .calibrate import calibrate_cell
    t0 = _cpu()
    res = calibrate_cell(m, a.cell)
    res["cpu_seconds"] = _cpu() - t0
    print(json.dumps(res, indent=1))
    return 0 if res["status"] == "ok" else 2


def cmd_dev_run(a, m):
    gates.require("C_dev_tuning", m["_sha256"])
    if not M.calibrated(m):
        raise SystemExit("manifest calibrated_rates pending; run Stage B first")
    t0 = _cpu()
    w = generate(m, a.cell, "dev", a.index, S.public_salt("dev"))
    recs, extra = R.run_policies(m, w)
    R.classify(recs, R.run_oracles(w, R.build_queries(recs)))
    agg = R.world_summary(recs, extra)
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, f"{a.cell}_dev_{a.index:04d}")
    with gzip.open(base + ".records.jsonl.gz", "wt") as fh:
        for r in recs:
            fh.write(json.dumps(r, sort_keys=True, default=list) + "\n")
    with open(base + ".summary.json", "w") as fh:
        json.dump({"manifest_sha256": m["_sha256"], "world_fingerprint": world_fingerprint(w),
                   "records_digest": R.records_digest(recs), "cpu_seconds": _cpu() - t0,
                   "agg": {f"{k[0]}#{k[1]}": v for k, v in agg.items()}}, fh, indent=1, sort_keys=True)
    print(base)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="e001a")
    p.add_argument("--manifest", default=M.DEFAULT_PATH)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    v = sub.add_parser("verify-salt")
    v.add_argument("--salt-file", required=True)
    sub.add_parser("smoke")
    c = sub.add_parser("calibrate")
    c.add_argument("--cell", required=True)
    d = sub.add_parser("dev-run")
    d.add_argument("--cell", required=True)
    d.add_argument("--index", type=int, required=True)
    d.add_argument("--out", default="runs")
    a = p.parse_args(argv)
    m = M.load(a.manifest)
    if a.cmd != "validate":
        errs = M.check(m)
        if errs:
            raise SystemExit(f"manifest cross-reference errors (stop before execution): {errs}")
    return {"validate": cmd_validate, "verify-salt": cmd_verify_salt, "smoke": cmd_smoke,
            "calibrate": cmd_calibrate, "dev-run": cmd_dev_run}[a.cmd](a, m)


if __name__ == "__main__":
    sys.exit(main())
