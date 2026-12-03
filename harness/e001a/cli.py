"""Command line (protocol §13). Every command that executes manifest-seeded
worlds checks e001a.gates first; held-out execution additionally requires a
locally supplied owner salt verified against the manifest commitment.

  python -m e001a.cli validate
  python -m e001a.cli verify-salt --salt-file PATH        # owner-side, offline; never prints the salt
  python -m e001a.cli smoke --out runs                    # Stage A (gated)
  python -m e001a.cli calibrate --cell P01 --out runs     # Stage B (gated; needs a passed Stage A)
  python -m e001a.cli dev-run --cell P01 --index 0 --out runs   # Stage C (gated)

Every stage runs under budget.StageRun: a cumulative per-stage CPU cap (children
included) kept in <out>/budget_ledger.json, the hard artifact cap, and incomplete-artifact
labelling when a cap halts the stage. B and C refuse to start without a passed Stage A
pilot whose projection for that stage is within its cap.
"""
import argparse
import json
import os
import sys

from . import manifest as M, gates, seeds as S, budget as B
from .world import generate, world_fingerprint
from . import runner as R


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


def _write_json(sr, name, obj):
    sr.write(os.path.join(sr.out_dir, name), (json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n").encode())


def _halted(stage, e):
    print(json.dumps({"stage": stage, "complete": False, "halted": str(e)}, indent=1))
    return 3


def _timing(sr, name, cpu):
    """Nondeterministic metadata, kept out of summaries but inside the artifact cap."""
    _write_json(sr, name, {"cpu_seconds_stage_cumulative": cpu})


def cmd_smoke(a, m):
    gates.require("A_pilot_smoke", m["_sha256"])
    _gated_ledger(a, m)
    from .smoke import run_smoke
    try:
        with B.StageRun(m, "A_pilot_smoke", a.out, ledger_path=a.ledger, require_reconciled_runs=True) as sr:
            B.preflight("A_pilot_smoke", sr.remaining(), out_dir=a.out)
            res = run_smoke(m, sr)
            passed = all(v is True for v in res["checks"].values()) and res.get("complete", False)
            res["passed"] = passed
            sr.led.d["pilot"] = {"passed": passed, "units": res.get("units"), "projection": res.get("projection"),
                                 "compression": res.get("compression")}
            _write_json(sr, "A_smoke_result.json", res)
            _timing(sr, "A_smoke.timing.json", sr.used())
            # no sr.close() here: the lock is held until __exit__'s final checkpoint
    except B.BudgetExceeded as e:
        return _halted("A_pilot_smoke", e)
    print(json.dumps(res, indent=1, default=str))
    return 0 if passed else 1


def _require_pilot(m, stage, ledger):
    """B/C need a director-approved, head- and manifest-bound readiness record (readiness.py);
    the old `pilot.passed` flag (False for the original Stage A FAIL) is no longer consulted
    and never overwritten."""
    from . import readiness
    try:
        return readiness.require(stage, m)
    except readiness.ReadinessRefused as e:
        raise SystemExit(f"readiness refused: {e}")


def _gated_ledger(a, m):
    """Gated stages use only the repository ledger: no alternate ledger, and every earlier
    execution must be externally reconciled before the next invocation."""
    if os.path.abspath(a.ledger) != os.path.abspath(B.LEDGER_PATH):
        raise SystemExit("gated stages must use the repository budget ledger (no alternate ledger)")
    # the unreconciled-run check is repeated authoritatively under the ledger lock (StageRun)


def cmd_calibrate(a, m):
    gates.require("B_calibration", m["_sha256"])
    _gated_ledger(a, m)
    _require_pilot(m, "B_calibration", a.ledger)
    from .calibrate import calibrate_cell
    try:
        with B.StageRun(m, "B_calibration", a.out, ledger_path=a.ledger, require_reconciled_runs=True) as sr:
            B.preflight("B_calibration", sr.remaining(), out_dir=a.out)
            try:
                res = calibrate_cell(m, a.cell, stage_run=sr)
            except R.OracleDisagreement as e:
                res = {"status": "stop_oracle_disagreement", "detail": str(e)}
            res.update(cell=a.cell, manifest_sha256=m["_sha256"], complete=True)
            _write_json(sr, f"B_calibration_{a.cell}.json", res)
            sr.set_outcome(a.cell, res["status"])        # only "ok" counts as a completed cell
            # budget trajectory at the cell boundary (advisory; not a stop rule)
            from . import amendment as AMD
            traj = B.trajectory(sr.led, "B_calibration", len(m["cells"]), sr.cap,
                                AMD.planning_target(m, "B_calibration"), current_run_id=sr.run_id)
            _write_json(sr, f"B_trajectory_after_{a.cell}.json", traj)
            print(json.dumps({"budget_trajectory": traj}, indent=1))
            _timing(sr, f"B_calibration_{a.cell}.timing.json", sr.used())
    except B.BudgetExceeded as e:
        return _halted("B_calibration", e)
    print(json.dumps({k: v for k, v in res.items() if k != "log"}, indent=1))
    return 0 if res["status"] == "ok" else 2


def cmd_dev_run(a, m):
    gates.require("C_dev_tuning", m["_sha256"])
    if not M.calibrated(m):
        raise SystemExit("manifest calibrated_rates pending; run Stage B first")
    _gated_ledger(a, m)
    _require_pilot(m, "C_dev_tuning", a.ledger)
    base = os.path.join(a.out, f"C_{a.cell}_dev_{a.index:04d}")
    try:
        with B.StageRun(m, "C_dev_tuning", a.out, ledger_path=a.ledger, require_reconciled_runs=True) as sr:
            B.preflight("C_dev_tuning", sr.remaining(), out_dir=a.out)
            u = sr.led.d["pilot"]["units"]
            n_cfg = sum(1 for _ in M.policy_configs(m))
            est = 1000 * n_cfg * (u["policy_s"] + B.AUTH_PER_REQUEST * 2 * (B.ORACLE_ORIGIN_FACTOR * u["oracle_s"]
                                                                             + u["auth_s"]))   # one world, worst case
            sr.check_next(est)
            w = generate(m, a.cell, "dev", a.index, S.public_salt("dev"))
            recs, extra = R.run_policies(m, w, on_unit=sr.check)
            R.classify(recs, R.run_oracles(w, R.build_queries(recs)))
            agg = R.world_summary(recs, extra)
            sr.write(base + ".records.jsonl.gz", B.gzip_bytes(B.jsonl_bytes(recs)))
            _write_json(sr, os.path.basename(base) + ".summary.json",
                        {"manifest_sha256": m["_sha256"], "world_fingerprint": world_fingerprint(w),
                         "records_digest": R.records_digest(recs), "complete": True,
                         "agg": {f"{k[0]}#{k[1]}": v for k, v in agg.items()}})
            _timing(sr, os.path.basename(base) + ".timing.json", sr.used())
    except B.BudgetExceeded as e:
        return _halted("C_dev_tuning", e)
    print(base)
    return 0


def cmd_diagnose_p01(a, m):
    """Bounded P01 reachability diagnostic (e001a.diagnostic; exploratory, never calibration).
    Refused unless the exact activation commit opens only its dedicated gate with exact
    bindings; single use; never writes calibrated rates."""
    from . import diagnostic as D
    plan, g = D.require_authority(m)                  # binding + exclusive gates + activation commit
    _gated_ledger(a, m)
    D.preflight_before_entry(plan, a.out, m, a.ledger)   # refusals here create no ledger entry
    points, status = {}, "diagnostic_complete"
    with D.DiagRun(m, a.out, plan["cpu_cap_s"], plan["artifact_cap_bytes"], g["authorized_by"],
                   ledger_path=a.ledger, require_reconciled_runs=True) as sr:
        B.preflight("B_calibration", sr.remaining(), out_dir=a.out)   # re-check under the run
        try:
            D.run_diagnostic(m, sr, plan, points)
        except (D.DiagnosticCapReached, D.DiagnosticRefused, R.OracleDisagreement) as e:
            status = f"diagnostic_stopped: {type(e).__name__}: {e}"[:2000]
        res = {"plan_id": plan["id"], "plan_sha256": D.plan_sha256(), "code_sha256": g["code_sha256"],
               "manifest_sha256": m["_sha256"], "authorized_by": g["authorized_by"], "status": status,
               "points": points, "summary": D.summarize(points), "calibrated_rates_written": False}
        sr.write_atomic(os.path.join(a.out, D.RESULT_NAME),
                        json.dumps(res, indent=1, sort_keys=True, default=str).encode())
        sr.set_outcome(D.LABEL, "diagnostic_complete" if status == "diagnostic_complete" else "diagnostic_stopped")
        _timing(sr, "P01_diagnostic.timing.json", sr.used())
    print(json.dumps({"status": status, "summary": res["summary"]["diagnostic_thresholds"]}, indent=1, default=str))
    return 0 if status == "diagnostic_complete" else 2


def cmd_charge_external(a, m):
    """Record an external CPU measurement (e.g. the watchdog's RUSAGE_CHILDREN) for a run;
    the ledger charges the higher of the internal and external values."""
    led = B.Ledger(m, a.ledger)
    e = led.charge_external(a.run_id, a.cpu, a.ref)
    print(json.dumps(e, indent=1))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="e001a")
    p.add_argument("--manifest", default=M.DEFAULT_PATH)
    p.add_argument("--ledger", default=B.LEDGER_PATH, help="persistent cumulative budget ledger")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    v = sub.add_parser("verify-salt")
    v.add_argument("--salt-file", required=True)
    sm = sub.add_parser("smoke")
    sm.add_argument("--out", default="runs")
    c = sub.add_parser("calibrate")
    c.add_argument("--cell", required=True)
    c.add_argument("--out", default="runs")
    d = sub.add_parser("dev-run")
    d.add_argument("--cell", required=True)
    d.add_argument("--index", type=int, required=True)
    d.add_argument("--out", default="runs")
    dg = sub.add_parser("diagnose-p01")
    dg.add_argument("--out", required=True)
    ce = sub.add_parser("charge-external")
    ce.add_argument("--run-id", required=True)
    ce.add_argument("--cpu", type=float, required=True)
    ce.add_argument("--ref", default="")
    a = p.parse_args(argv)
    m = M.load(a.manifest)
    if a.cmd != "validate":
        errs = M.check(m)
        if errs:
            raise SystemExit(f"manifest cross-reference errors (stop before execution): {errs}")
    return {"validate": cmd_validate, "verify-salt": cmd_verify_salt, "smoke": cmd_smoke,
            "calibrate": cmd_calibrate, "dev-run": cmd_dev_run, "diagnose-p01": cmd_diagnose_p01,
            "charge-external": cmd_charge_external}[a.cmd](a, m)


if __name__ == "__main__":
    sys.exit(main())
