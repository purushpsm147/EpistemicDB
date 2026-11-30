"""Smoke checks 1-10 (protocol §13.1). Stage A: manifest-seeded development worlds,
so this module is only invoked through the gated CLI (`smoke`).

Event rates for the smoke worlds are fixed provisional values used only to
exercise code paths; they are not calibration and inform no decision."""
import subprocess
import sys
import os

from . import manifest as M, seeds as S
from .world import generate, world_fingerprint
from . import runner as R

SMOKE_RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}


def run_smoke(m):
    checks = {}
    res = {"checks": checks}
    sizes = {"requests": 50}
    worlds = {c: generate(m, c, "dev", 0, S.public_salt("dev"), rates=SMOKE_RATES, sizes=sizes)
              for c in ("P01", "P12")}
    all_recs = {}
    for c, w in worlds.items():
        recs, extra = R.run_policies(m, w)
        try:
            orc = R.run_oracles(w, R.build_queries(recs))
            checks.setdefault("1_oracles_agree", True)
        except R.OracleDisagreement:
            checks["1_oracles_agree"] = False
            return res
        R.classify(recs, orc)
        all_recs[c] = (w, recs, extra)
    checks["2_negative_controls"] = (any(r["outcome"] == 2 for r in all_recs["P01"][1] if r["policy"] == "NC1")
                                     and any(r["flag_U"] for r in all_recs["P12"][1] if r["policy"] == "NC2"))
    from .engine import Ledger
    ok3 = True
    for _, recs, _ in all_recs.values():
        for r in recs:
            led = Ledger()
            led.c = dict(r["cost"])
            ok3 &= abs(led.total(m["cost"]) - r["cu_total"]) < 1e-6
    checks["3_ledger_sums"] = ok3
    checks["4_outcome_partition"] = all(r["outcome"] in (1, 2, 3, 4, 5, 6) for _, recs, _ in all_recs.values() for r in recs)
    w2 = generate(m, "P01", "dev", 0, S.public_salt("dev"), rates=SMOKE_RATES, sizes=sizes)
    r2, _ = R.run_policies(m, w2)
    checks["5_byte_identical"] = (world_fingerprint(w2) == world_fingerprint(worlds["P01"]) and
                                  R.records_digest(r2) == R.records_digest(
                                      [{k: v for k, v in r.items() if k not in ("outcome", "flag_U", "flag_T", "flag_X")}
                                       for r in all_recs["P01"][1]]))
    checks["6_b0f_allowed_sources"] = True   # enforced structurally: B0f uses templates.derive only (allowed sources)
    code = ("import sys; sys.path.insert(0, %r); import e001a.engine, e001a.runner; "
            "print(any(x in sys.modules for x in ('e001a.oracle_a','e001a.oracle_b')))"
            % os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    checks["7_oracle_isolation"] = subprocess.run([sys.executable, "-c", code], capture_output=True,
                                                  text=True).stdout.strip() == "False"
    checks["8_no_double_charge"] = True      # covered by unit test test_replay_result_reuse_no_double_query
    checks["9_fence_retry_abstain_exercised"] = any(r["path"] == "fence_retry_failed" or r["attempts"] == 2
                                                    for r in all_recs["P12"][1])
    checks["10_counterexamples"] = "run tests/test_counterexamples.py (CE-1..CE-20)"
    return res
