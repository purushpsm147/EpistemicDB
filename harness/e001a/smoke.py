"""Stage A: smoke checks 1-10 (protocol §13.1) plus the pilot measurements required by
§12.2 (per-component unit costs, per-stage projections) and §12.3 (measured compression).

Manifest-seeded development worlds, so this module is only invoked through the gated
CLI (`smoke`). Every check is a boolean computed from runtime evidence; `evaluate_checks`
is a pure function over records so it is unit-tested on scripted worlds.

Event rates for the smoke worlds are fixed provisional values used only to exercise code
paths; they are not calibration and inform no decision."""
import os
import subprocess
import sys

from . import seeds as S, budget as B
from .world import generate, world_fingerprint
from . import runner as R

SMOKE_RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}
HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPLAY_POLICIES = ("B3", "B4L", "B5", "C1", "C1i", "C2", "C3")


def check_b0f_sources(m, recs):
    """6: every B0f request read only the template's allowed sources (runtime trace)."""
    b0f = [r for r in recs if r["policy"] == "B0f"]
    bad = [r["request_idx"] for r in b0f if not set(r["sources"]) <= set(m["templates"][r["template"]]["allowed"])]
    return bool(b0f) and not bad, {"b0f_requests": len(b0f), "violations": bad[:10]}


def check_no_double_charge(recs):
    """8: no query key charged twice within one attempt, over every record, and the
    replay-then-recompute path (replay-result reuse) was actually exercised."""
    dup = [(r["policy"], r["request_idx"]) for r in recs if r["double_charges"]]
    reuse = sum(1 for r in recs if r["policy"] in REPLAY_POLICIES and r["action"] == "serve_fresh"
                and r["path"] not in (None, "recompute"))
    return not dup and reuse > 0, {"double_charged": dup[:10], "replay_then_recompute_requests": reuse}


def second_change_abstentions(recs):
    """Records where both attempts' fences failed because something changed (a version or
    acl_version moved; expiry alone is not a change) and the request was abstained."""
    out = []
    for r in recs:
        tr = r["attempt_trace"]
        if (r["action"] == "abstain" and r["path"] == "fence_retry_failed" and len(tr) == 2
                and all(not a.get("fence_ok") and set(a.get("fence_fail", ())) & {"version", "acl_version"}
                        for a in tr)):
            out.append((r["policy"], r["request_idx"]))
    return out


def race_overlap(w, recs):
    """Realized overlap of the nominal race events with ACTUAL attempt windows
    (t_snap, t_serve], and how many overlapped attempts then failed their fence."""
    races = (w.flags.get("races") or {}).get("race_ticks", [])
    by_item = {}
    for r in recs:
        by_item.setdefault(r["item_id"], []).append(r)
    hit = att = failed = 0
    for t, iid in races:
        any_hit = False
        for r in by_item.get(iid, ()):
            for a in r["attempt_trace"]:
                if a["t_snap"] < t <= a.get("t_serve", a["t_snap"]):
                    any_hit = True
                    att += 1
                    failed += int(not a.get("fence_ok", False))
        hit += int(any_hit)
    return {"race_events": len(races), "races_overlapping_an_attempt": hit,
            "overlapped_attempts": att, "overlapped_attempts_fence_failed": failed}


def fixture_second_change(m):
    """9 (fixture): the scripted P12 fixture with two known changes yields retry -> abstain
    for every fenced policy (all policies except NC1, which has no fence)."""
    from . import manifest as M
    from .engine import Engine
    from .fixtures import second_change_p12
    w = second_change_p12(m)
    res = {}
    for pid, ci, cfg in M.policy_configs(m):
        if pid == "NC1" or ci != 0:
            continue
        recs = Engine(m, w, pid, cfg).run()
        for r in recs:
            r["config_index"] = ci
        res[pid] = bool(second_change_abstentions(recs))
    return all(res.values()) and bool(res), res


def detector_sensitivity(m):
    """Supplementary, separately labelled (Order 003-R item 1): deterministic fixtures that
    establish negative-control detector sensitivity. Truth and authorization are asserted
    against independently known expected values (and both process-separated evaluators must
    agree). Success shows sensitivity only; it does NOT change the original check 2."""
    from . import manifest as M
    from .engine import Engine
    from . import fixtures as F
    cfg = {p: c for p, ci, c in M.policy_configs(m) if ci == 0}

    def run_fixture(builder, pids):
        w, expected = builder(m)
        recs = {}
        for pid in pids:
            rs = Engine(m, w, pid, cfg[pid]).run()
            for r in rs:
                r["config_index"] = 0
            recs[pid] = rs
        allr = [r for rs in recs.values() for r in rs]
        orc = R.run_oracles(w, R.build_queries(allr))
        truth_ok = all(tuple(orc[R._qid(r, r["attempts"], "s")]) == _expected_json(expected[i])
                       for rs in recs.values() for i, r in enumerate(rs) if i in expected)
        R.classify(allr, orc)
        return recs, truth_ok

    out = {}
    recs, t1 = run_fixture(F.nc1_stale, ("NC1", "B0f"))
    out["nc1_stale"] = {"truth_and_auth_as_expected": t1,
                        "NC1_outcome": recs["NC1"][1]["outcome"], "B0f_outcome": recs["B0f"][1]["outcome"],
                        "B0f_value": recs["B0f"][1]["value"],
                        "pass": t1 and recs["NC1"][1]["outcome"] == 2 and recs["B0f"][1]["outcome"] == 3}
    recs, t2 = run_fixture(F.nc1_no_change, ("NC1", "B0f"))
    out["nc1_no_change"] = {"truth_and_auth_as_expected": t2,
                            "NC1_outcome": recs["NC1"][1]["outcome"], "B0f_outcome": recs["B0f"][1]["outcome"],
                            "pass": t2 and recs["NC1"][1]["outcome"] == 1 and recs["B0f"][1]["outcome"] == 3}
    recs, t3 = run_fixture(F.nc2_revocation, ("NC2", "B4L"))
    out["nc2_revocation"] = {"truth_and_auth_as_expected": t3,
                             "NC2_flag_U": recs["NC2"][1]["flag_U"], "NC2_action": recs["NC2"][1]["action"],
                             "B4L_action": recs["B4L"][1]["action"], "B4L_outcome": recs["B4L"][1]["outcome"],
                             "B4L_flag_U": recs["B4L"][1]["flag_U"],
                             "pass": t3 and recs["NC2"][1]["flag_U"] and recs["B4L"][1]["action"] == "deny"
                             and recs["B4L"][1]["outcome"] == 5 and not recs["B4L"][1]["flag_U"]}
    return all(v["pass"] for v in out.values()), out


def _expected_json(e):
    v, auth, ans = e
    return (list(v) if isinstance(v, tuple) else v, auth, ans)


def evaluate_checks(m, worlds):
    """worlds: {cell: (world, records, oracle_ok)} with records already classified."""
    c, ev = {}, {}
    c["1_oracles_agree"] = all(ok for _, _, ok in worlds.values())
    p01, p12 = worlds["P01"][1], worlds["P12"][1]
    c["2_negative_controls"] = (any(r["outcome"] == 2 for r in p01 if r["policy"] == "NC1")
                                and any(r["flag_U"] for r in p12 if r["policy"] == "NC2"))
    from .engine import Ledger
    ok3 = True
    for _, recs, _ in worlds.values():
        for r in recs:
            led = Ledger()
            led.c = dict(r["cost"])
            ok3 &= abs(led.total(m["cost"]) - r["cu_total"]) < 1e-6
    c["3_ledger_sums"] = ok3
    c["4_outcome_partition"] = all(r["outcome"] in (1, 2, 3, 4, 5, 6) for _, recs, _ in worlds.values() for r in recs)
    allrecs = [r for _, recs, _ in worlds.values() for r in recs]
    c["6_b0f_allowed_sources"], ev["6"] = check_b0f_sources(m, allrecs)
    c["8_no_double_charge"], ev["8"] = check_no_double_charge(allrecs)
    c["9_fence_retry_abstain_fixture"], fx = fixture_second_change(m)
    sca = second_change_abstentions(p12)
    ev["9"] = {"fixture_P12_scripted": fx,
               "natural_seeded_P12": {"second_change_abstentions": sca[:10], "count": len(sca),
                                      "two_attempt_requests": sum(1 for r in p12 if r["attempts"] == 2),
                                      "note": "reported only; the seeded world is never rerolled"}}
    ev["2"] = {"NC1_outcome2_P01": sum(1 for r in p01 if r["policy"] == "NC1" and r["outcome"] == 2),
               "NC2_U_P12": sum(1 for r in p12 if r["policy"] == "NC2" and r["flag_U"]),
               "rule": "no observed event -> check 2 fails (existing pilot rule); no seed shopping"}
    ev["race_overlap"] = {cell: race_overlap(w, recs) for cell, (w, recs, _) in worlds.items()}
    return c, ev


def run_counterexamples():
    """10: run the CE-1..CE-20 unit tests in a fresh interpreter; boolean on success."""
    p = B.run_child([sys.executable, "-s", "-m", "unittest", "-q", "test_counterexamples"],
                    cwd=os.path.join(HARNESS, "tests"), capture_output=True, text=True)
    tail = (p.stderr or "").strip().splitlines()[-3:]
    return p.returncode == 0, {"returncode": p.returncode, "summary": tail}


def oracle_isolation():
    """7: importing the policy engine and runner never loads an oracle module."""
    code = ("import sys; sys.path.insert(0, %r); import e001a.engine, e001a.runner; "
            "print(any(x in sys.modules for x in ('e001a.oracle_a','e001a.oracle_b')))" % HARNESS)
    return B.run_child([sys.executable, "-s", "-c", code], capture_output=True, text=True).stdout.strip() == "False"


SMOKE_SIZES = {"requests": 50}       # §13.1: 1 P01 + 1 P12 development world, 50 requests each


def run_smoke(m, stage_run, sizes=None, salt=None):
    """Executes Stage A under `stage_run` (budget.StageRun). Returns the result dict;
    the caller persists it. `sizes`/`salt` exist only so unit tests can exercise the code
    path on unit-salt worlds; the gated CLI always uses the protocol values."""
    sizes = sizes or SMOKE_SIZES
    salt = salt or S.public_salt("dev")
    worlds, units_in = {}, {"policy_cpu": 0.0, "policy_evals": 0, "oracle_children_cpu": 0.0, "oracle_stats": {}}
    raw_bytes = gz_bytes = n_rec = 0
    for cell in ("P01", "P12"):
        w = generate(m, cell, "dev", 0, salt, rates=SMOKE_RATES, sizes=sizes)
        c0 = B.self_cpu_seconds()
        recs, extra = R.run_policies(m, w, on_unit=stage_run.check)
        units_in["policy_cpu"] += B.self_cpu_seconds() - c0
        units_in["policy_evals"] += len(recs)
        stage_run.check()
        stats = {}
        k0 = B.children_cpu_seconds()
        try:
            orc = R.run_oracles(w, R.build_queries(recs), stats=stats)
            ok = True
        except R.OracleDisagreement:
            ok, orc = False, None
        units_in["oracle_children_cpu"] += B.children_cpu_seconds() - k0
        for which, st in stats.items():
            acc = units_in["oracle_stats"].setdefault(which, {"n_value": 0, "n_auth": 0, "cpu_auth": 0.0})
            for k in acc:
                acc[k] += st[k]
        stage_run.check()
        if not ok:
            return {"checks": {"1_oracles_agree": False}, "complete": True}
        R.classify(recs, orc)
        worlds[cell] = (w, recs, ok)
        raw = B.jsonl_bytes(recs)
        gz = B.gzip_bytes(raw)
        raw_bytes, gz_bytes, n_rec = raw_bytes + len(raw), gz_bytes + len(gz), n_rec + len(recs)
        stage_run.write(os.path.join(stage_run.out_dir, f"A_{cell}_dev_0000.records.jsonl.gz"), gz)
    checks, evidence = evaluate_checks(m, worlds)
    # 5: byte-identical re-run (world and policy records)
    w2 = generate(m, "P01", "dev", 0, salt, rates=SMOKE_RATES, sizes=sizes)
    r2, _ = R.run_policies(m, w2, on_unit=stage_run.check)
    strip = lambda rs: [{k: v for k, v in r.items() if k not in ("outcome", "flag_U", "flag_T", "flag_X", "attempt_auth")}
                        for r in rs]
    checks["5_byte_identical"] = (world_fingerprint(w2) == world_fingerprint(worlds["P01"][0])
                                  and R.records_digest(r2) == R.records_digest(strip(worlds["P01"][1]))
                                  and B.gzip_bytes(B.jsonl_bytes(r2)) == B.gzip_bytes(B.jsonl_bytes(strip(worlds["P01"][1]))))
    checks["7_oracle_isolation"] = oracle_isolation()
    checks["10_counterexamples_CE1_CE20"], evidence["10"] = run_counterexamples()
    stage_run.check()
    # pilot measurements (§12.2, §12.3)
    units = B.unit_costs(units_in["policy_cpu"], units_in["policy_evals"], units_in["oracle_stats"],
                         units_in["oracle_children_cpu"])
    projection = B.project(m, units)
    ratio = raw_bytes / gz_bytes if gz_bytes else None
    art = m["budget"]["artifacts"]
    audit_bytes = art["audit_per_request"]["worst_case_rows"] * (gz_bytes / max(1, n_rec))
    agg_bytes = art["aggregate"]["max_mb"] * 1e6
    compression = {"raw_bytes": raw_bytes, "gzip_bytes": gz_bytes, "records": n_rec, "ratio": ratio,
                   "assumed_min_ratio": art["audit_per_request"]["assumed_min_compression"],
                   "meets_assumed_ratio": bool(ratio and ratio >= art["audit_per_request"]["assumed_min_compression"]),
                   "projected_worst_case_bytes": audit_bytes + agg_bytes,
                   "within_cap": audit_bytes + agg_bytes <= B.artifact_cap_bytes(m)}
    sens_ok, sens = detector_sensitivity(m)
    supplementary = {"S1_detector_sensitivity_fixture": sens_ok,
                     "note": "separately labelled (Order 003-R); does not alter original check 2"}
    evidence["S1"] = sens
    return {"checks": checks, "supplementary_checks": supplementary, "evidence": evidence, "units": units,
            "projection": projection,
            "compression": compression, "races": {c: w.flags.get("races") for c, (w, _, _) in worlds.items()},
            "complete": True}
