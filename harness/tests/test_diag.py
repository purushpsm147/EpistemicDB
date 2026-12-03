"""Order 003-R7: bounded P01 reachability diagnostic, PROPOSAL tests only. No world is
generated and no diagnostic is run: control flow uses fakes; measurement equivalence uses
a scripted micro-world (not manifest-seeded, not a diagnostic run)."""
import json
import os
import shutil
import tempfile
import unittest

from util import MANIFEST, make_world, sup, Item, tl
from e001a import budget as B, calibrate as C, diagnostic as D, readiness as RD

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HEAD = "57837d77ca927a593c9d2b4bbd07179081051cda"


def gate_entry(**over):
    g = {"open": True, "manifest_sha256": MANIFEST["_sha256"], "diagnostic_review_id": 123,
         "authorized_by": RD.REVIEW_URL.format(123), "reviewed_head": HEAD, "code_sha256": RD.code_sha256(),
         "plan_sha256": D.plan_sha256()}
    g.update(over)
    return g


def write_gates(d, entry):
    p = os.path.join(d, "gates.json")
    gates = {s: {"open": False} for s in ("A_pilot_smoke", "B_calibration", "C_dev_tuning", "D_heldout", "F_sweep")}
    if entry is not None:
        gates[D.DIAG_GATE] = entry
    with open(p, "w") as fh:
        json.dump(gates, fh)
    return p


class Plan(unittest.TestCase):
    def test_plan_matches_frozen_grid_and_limits(self):
        plan = D.load_plan()
        self.assertEqual(len(plan["points"]), 5)
        self.assertEqual([p["role"] for p in plan["points"]][:2], ["confirmatory", "confirmatory"])
        self.assertFalse(plan["writes_calibrated_rates"])
        self.assertLessEqual(plan["cpu_cap_s"], 600)
        self.assertLess(plan["watchdog_wall_s"] + plan["watchdog_grace_s"] + B.FINALIZATION_S, plan["cpu_cap_s"])
        for _, rm, rf, rn in D.GRID:
            self.assertLessEqual(max(rm, rf, rn), 30)                   # exact Knuth branch of rng.poisson
            self.assertNotIn(rf, (0, 0.5, 0.75, 0.875) )                # no repeat of the observed r_f <= 1 path
            ticks = MANIFEST["world"]["ticks"]
            expected = ticks * (rm + rf + rn)
            self.assertGreater(plan["max_events_per_world"], 1.2 * expected + 2 * ticks)

    def test_tampered_plan_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "plan.json")
            plan = json.load(open(D.PLAN_PATH))
            for mutate in (lambda x: x["points"][0].update(r_f=17), lambda x: x.update(world_indices=[0, 1, 2]),
                           lambda x: x.update(writes_calibrated_rates=True), lambda x: x.update(cpu_cap_s=900),
                           lambda x: x["points"].append({"id": "D6", "r_mat": 0.1, "r_f": 64, "r_nonf": 64})):
                q = json.loads(json.dumps(plan))
                mutate(q)
                json.dump(q, open(p, "w"))
                with self.assertRaises(D.DiagnosticRefused):
                    D.load_plan(p)


class Authority(unittest.TestCase):
    def test_repository_has_no_diagnostic_gate(self):
        with self.assertRaises(D.DiagnosticRefused):
            D.require_authority(MANIFEST)
        self.assertNotIn(D.DIAG_GATE, json.load(open(os.path.join(REPO, "harness", "STAGE_GATES.json"))))

    def test_exact_binding_accepted_and_every_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as d:
            plan, g = D.require_authority(MANIFEST, gates_path=write_gates(d, gate_entry()))
            self.assertEqual(g["diagnostic_review_id"], 123)
            for bad in (dict(open=False), dict(open="true"), dict(manifest_sha256="0" * 64), dict(manifest_sha256=""),
                        dict(code_sha256="0" * 64), dict(plan_sha256="0" * 64), dict(diagnostic_review_id=None),
                        dict(diagnostic_review_id=True), dict(authorized_by=RD.REVIEW_URL.format(124)),
                        dict(reviewed_head="abc"), dict(reviewed_head=None)):
                with self.assertRaises(D.DiagnosticRefused, msg=bad):
                    D.require_authority(MANIFEST, gates_path=write_gates(d, gate_entry(**bad)))
            with self.assertRaises(D.DiagnosticRefused):
                D.require_authority(MANIFEST, gates_path=write_gates(d, None))

    def test_b_calibration_gate_is_not_diagnostic_authority(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_gates(d, None)
            gates = json.load(open(p))
            gates["B_calibration"] = gate_entry()
            json.dump(gates, open(p, "w"))
            with self.assertRaises(D.DiagnosticRefused):
                D.require_authority(MANIFEST, gates_path=p)

    def test_cli_refuses_without_authority(self):
        from e001a import cli
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(D.DiagnosticRefused):
                cli.main(["diagnose-p01", "--out", d])
            self.assertEqual(os.listdir(d), [])                            # nothing written


class RunCap(unittest.TestCase):
    def test_cap_stops_without_halting_b(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            with self.assertRaises(D.DiagnosticCapReached):
                with D.DiagRun(MANIFEST, d, 1e-3, ledger_path=p, run_id="diag") as sr:
                    self.assertLessEqual(sr.remaining(), 1e-3)
                    sr.check()
            led = B.Ledger(MANIFEST, p)
            self.assertEqual(led.d["halted"], {})                          # B stage NOT halted
            self.assertEqual(led.entry("diag")["outcome"], "aborted")
            self.assertEqual(led.entry("diag")["stage"], "B_calibration")

    def test_remaining_is_min_of_b_and_run_cap(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            sr = D.DiagRun(MANIFEST, d, 600, ledger_path=p, run_id="r")
            try:
                self.assertLessEqual(sr.remaining(), 600)
                self.assertLessEqual(sr.remaining(), B.StageRun.remaining(sr))
            finally:
                sr.close()


class FakeRun(unittest.TestCase):
    def _fakes(self, events=1000):
        calls = []

        def gen(m, cell, split, i, salt, rates=None, base_cache=None):
            calls.append((cell, split, i, salt, dict(rates)))
            return ("w", i)

        def measure(w, m):
            return {"totals": {"intervals": 100, "material": 5, "immaterial": 42, "requests": 120,
                               "answerable": 90, "reuse_opportunity": 40}, "strata": {}, "events": events}
        return calls, gen, measure

    def test_visits_exactly_the_grid_in_order(self):
        calls, gen, measure = self._fakes()
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            with D.DiagRun(MANIFEST, d, 600, ledger_path=p, run_id="f") as sr:
                pts = {}
                D.run_diagnostic(MANIFEST, sr, D.load_plan(), pts, measure=measure, gen=gen)
        exp = [("P01", "dev", i, "dev-public", {"r_mat": rm, "r_f": rf, "r_nonf": rn})
               for _, rm, rf, rn in D.GRID for i in D.WORLD_INDICES]
        self.assertEqual(calls, exp)
        self.assertEqual(list(pts), [g[0] for g in D.GRID])
        s = D.summarize(pts)
        self.assertEqual(s["endpoints"]["E1_p_immaterial_D1_ge_0.40"], "supported")   # constant 0.42 -> zero variance
        self.assertEqual(s["endpoints"]["E2_p_material_D2_le_0.06"], "supported")

    def test_event_limit_refuses_and_keeps_partial(self):
        calls, gen, measure = self._fakes(events=10 ** 6)
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            pts = {}
            with self.assertRaises(D.DiagnosticRefused):
                with D.DiagRun(MANIFEST, d, 600, ledger_path=p, run_id="e") as sr:
                    D.run_diagnostic(MANIFEST, sr, D.load_plan(), pts, measure=measure, gen=gen)
            self.assertEqual(list(pts), ["D1"])
            self.assertEqual(len(calls), 1)

    def test_classify(self):
        self.assertEqual(D.classify({"ci95": [0.41, 0.45]}, 0.40, "ge"), "supported")
        self.assertEqual(D.classify({"ci95": [0.30, 0.39]}, 0.40, "ge"), "not_supported")
        self.assertEqual(D.classify({"ci95": [0.35, 0.45]}, 0.40, "ge"), "inconclusive")
        self.assertEqual(D.classify({"ci95": [0.03, 0.05]}, 0.06, "le"), "supported")
        self.assertEqual(D.classify({"ci95": [0.07, 0.09]}, 0.06, "le"), "not_supported")
        self.assertEqual(D.classify({"ci95": None}, 0.06, "le"), "inconclusive")

    def test_never_writes_manifest_or_calibrated_rates(self):
        import inspect
        src = inspect.getsource(D)
        self.assertNotIn("DEFAULT_PATH", src)
        self.assertNotIn("open(PLAN_PATH, \"w", src)


class MeasureEquivalence(unittest.TestCase):
    def test_strata_totals_equal_measure_full_on_micro_world(self):
        t1 = Item(0, "T1_EXIST_POINT", {"k": 0, "w": 2})
        t2 = Item(1, "T2_EXIST_ANY", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 20.0), 3: sup(0, 1, 30.0)}, items=[t1, t2],
                       requests=[(10, 0, "p0"), (12, 1, "p0"), (30, 0, "p0"), (31, 1, "p0"), (50, 0, "p0"),
                                 (52, 1, "p0"), (70, 1, "p0")],
                       events=[(20, "sup_upd", (2, "notes", "x" * 16)), (21, "sup_upd", (1, "eligible", False)),
                               (40, "sup_upd", (2, "eligible", False)), (60, "sup_upd", (3, "price", 5.0))])
        ref = C.measure_full(w, MANIFEST)
        got = D.measure_strata(w, MANIFEST)
        for k in ("intervals", "material", "immaterial", "requests", "answerable", "reuse_opportunity"):
            self.assertEqual(got["totals"][k], ref[k], k)
        self.assertGreater(ref["immaterial"], 0)
        self.assertGreater(ref["material"], 0)
        for field in ("intervals", "material", "immaterial"):
            self.assertEqual(sum(v[field] for k, v in got["strata"].items() if k.startswith("template:")),
                             got["totals"][field])
            self.assertEqual(sum(v[field] for k, v in got["strata"].items() if k.startswith("popularity:")),
                             got["totals"][field])


if __name__ == "__main__":
    unittest.main()
