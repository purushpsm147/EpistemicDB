"""Analysis rules, tuning freeze, calibration measurement and execution gates."""
import copy
import json
import os
import unittest

from util import make_world, sup, MANIFEST, Item
from e001a import analysis as A, gates, tuning, calibrate


def agg(o1=10, o2=0, o3=5, o4=0, o5=0, o6=0, U=0, cu=100.0):
    o = [0, o1, o2, o3, o4, o5, o6]
    R = sum(o)
    return {"R": R, "o": o, "U": U, "T": 0, "X": 0, "served": o1 + o2 + o3 + o4, "cu": cu, "CA": o1 + o3}


class Stats(unittest.TestCase):
    def test_cp_upper_matches_protocol_numbers(self):
        self.assertAlmostEqual(A.cp_upper(0, 60), 0.0487, places=4)
        self.assertAlmostEqual(A.cp_upper(1, 50), 0.0914, places=4)
        self.assertAlmostEqual(A.cp_upper(1, 60), 0.0766, places=4)
        self.assertAlmostEqual(A.cp_upper(2, 60), 0.1012, places=4)

    def test_common_screen(self):
        ok, fails, ub = A.common_screen([agg()] * 60)
        self.assertTrue(ok)
        self.assertFalse(A.common_screen([agg()] * 59 + [agg(o4=1)])[0])
        self.assertFalse(A.common_screen([agg()] * 59 + [agg(U=1)])[0])

    def test_s2_screen_uses_actual_evidence_n(self):
        worlds = [agg(o1=100, o2=2)] + [agg()] * 49 + [agg(o1=0, o2=0)] * 10
        ok, info = A.s2_screen(worlds)
        self.assertEqual(info["n_ev"], 50)
        self.assertTrue(ok)
        worlds2 = [agg(o1=100, o2=2)] * 2 + [agg()] * 58
        self.assertFalse(A.s2_screen(worlds2)[0])

    def test_zero_denominator_replicate_is_blocker(self):
        xs = [agg(o1=0, o3=0, o5=5)] * 5 + [agg()]
        with self.assertRaises(A.AnalysisBlocker):
            A.paired_bootstrap(xs, [agg()] * 6, A.saving_stat, 500, 1)

    def test_h1_cell_statuses(self):
        y = [agg(cu=100.0)] * 60
        c1_good = [agg(cu=50.0)] * 60
        r = A.h1_cell(c1_good, y, y, resamples=500)
        self.assertEqual(r["status"], "supported")
        r = A.h1_cell([agg(cu=99.0)] * 60, y, y, resamples=500)
        self.assertEqual(r["status"], "no_meaningful_effect")
        r = A.h1_cell([agg(o2=1, cu=10.0)] * 60, y, y, resamples=500)
        self.assertEqual(r["status"], "ineligible")      # screen failure is not evidence of <=10%

    def test_decision_rules(self):
        cells = {f"P0{i}": {"status": "no_meaningful_effect"} for i in range(1, 9)}
        self.assertEqual(A.decide(cells)[0][0], "K1")
        cells["P08"] = {"status": "inconclusive"}
        self.assertEqual(A.decide(cells)[0][0], "K1-N")
        cells = {f"P0{i}": {"status": "fail_to_reject"} for i in range(1, 9)}
        self.assertEqual(A.decide(cells)[0][0], "K1'")
        cells["P05"] = {"status": "supported"}
        fired = dict(A.decide(cells))
        self.assertIn("K3", fired)


class MoreRules(unittest.TestCase):
    def test_k4_erosion_undefined_when_no_control_saving(self):
        self.assertIsNone(A.h3d_erosion(0.1, 0.0))
        self.assertIsNone(A.k4(None, 0.0, True))
        self.assertEqual(A.k4(A.h3d_erosion(0.05, 0.2), 0.0, True), ("K4", ["erosion"]))

    def test_k5_k6_not_vacuous(self):
        self.assertEqual(A.k5_k6({}), [])
        c = {"P01": {"cpca_c1": 99.0, "cpca_best_replay": 100.0, "cpca_best_policy": 98.0, "replay_eligible": True}}
        self.assertEqual([k for k, _ in A.k5_k6(c)], ["K5", "K6"])
        c["P01"]["replay_eligible"] = False
        self.assertEqual(A.k5_k6(c), [])

    def test_k2_requires_no_h1_support(self):
        r = {"P01": {"candidate_pass": True, "comparator_pass": True, "lower": 0.2}}
        self.assertEqual(A.k2(r, h1_supported=False), ("K2", ["P01"]))
        self.assertIsNone(A.k2(r, h1_supported=True))


class Tuning(unittest.TestCase):
    def _m(self, resamples=300):
        m = copy.deepcopy(MANIFEST)
        m["analysis"]["bootstrap"]["resamples"] = resamples
        m["utility"]["bootstrap_resamples"] = resamples
        return m

    @staticmethod
    def _w(aggs):
        return {i: a for i, a in enumerate(aggs)}

    def test_freeze_selects_cheapest_passing_baseline_and_s2_filter(self):
        good = [agg(cu=100.0)] * 20
        dev = {("B0f", 0): good, ("B0", 0): [agg(cu=120.0)] * 20, ("B1", 0): [agg(o2=1, cu=10.0)] * 20,
               ("B4L", 0): [agg(cu=80.0)] * 20, ("C2", 0): [agg(cu=60.0)] * 20, ("C3", 0): [agg(cu=70.0)] * 20,
               ("B5", 0): [agg(o1=0, o3=0, o5=15, cu=1.0)] * 20}
        f = tuning.freeze("P01", {k: self._w(v) for k, v in dev.items()}, self._m())
        self.assertEqual(f["comparator"], {"policy": "B4L", "config_index": 0})
        self.assertEqual(f["s2_candidate"], "C2")
        self.assertTrue(f["k2_evaluable"])
        self.assertEqual(f["bootstrap_resamples"], 300)
        self.assertIn("zero correct-authorized", f["config_status_common"]["B5#0"])
        self.assertEqual(len(f["sha256"]), 64)

    def test_freeze_uses_manifest_resamples(self):
        self.assertEqual(MANIFEST["analysis"]["bootstrap"]["resamples"], 10000)
        import inspect
        self.assertNotIn("resamples=", str(inspect.signature(tuning.freeze)))

    def test_freeze_requires_exactly_20_paired_worlds(self):
        m = self._m()
        dev = {("B0f", 0): self._w([agg()] * 20), ("B4L", 0): self._w([agg()] * 19)}
        with self.assertRaises(A.AnalysisBlocker):
            tuning.freeze("P01", dev, m)
        dev[("B4L", 0)] = {i + 1: agg() for i in range(20)}       # 20 worlds, but not the same ones
        with self.assertRaises(A.AnalysisBlocker):
            tuning.freeze("P01", dev, m)
        with self.assertRaises(A.AnalysisBlocker):                 # list input (unpaired) refused
            tuning.freeze("P01", {("B0f", 0): [agg()] * 20}, m)

    def test_freeze_zero_ca_b0f_is_blocker(self):
        dev = {("B0f", 0): self._w([agg(o1=0, o3=0, o5=15)] * 20)}
        with self.assertRaises(A.AnalysisBlocker):
            tuning.freeze("P01", dev, self._m())


class CalibrationMeasure(unittest.TestCase):
    def test_measure_labels_material_by_oracle(self):
        it = Item(0, "T2_EXIST_ANY", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 20.0)}, items=[it],
                       requests=[(10, 0, "p0"), (30, 0, "p0"), (50, 0, "p0")],
                       events=[(20, "sup_upd", (1, "eligible", False)), (40, "sup_upd", (2, "eligible", False))])
        pm, pi = calibrate.measure(w, MANIFEST)
        self.assertAlmostEqual(pm, 0.5)    # only the second interval changes the boolean (CE-12 logic)
        self.assertAlmostEqual(pi, 0.5)


class Gates(unittest.TestCase):
    """Order 003-A (review 6124415023): only A_pilot_smoke may be open, and only for the
    exact manifest SHA-256; every other stage stays closed; fail-closed otherwise."""
    def test_only_stage_a_open_for_exact_manifest(self):
        g = gates.load()
        for s in ("B_calibration", "C_dev_tuning", "D_heldout", "F_sweep"):
            self.assertFalse(g[s]["open"], s)
            with self.assertRaises(gates.GateClosed):
                gates.require(s, MANIFEST["_sha256"])
        a = g["A_pilot_smoke"]
        if a.get("open"):
            self.assertEqual(a["manifest_sha256"], MANIFEST["_sha256"])
            self.assertIn("6124415023", a["authorized_by"])
            gates.require("A_pilot_smoke", MANIFEST["_sha256"])
            with self.assertRaises(gates.GateClosed):
                gates.require("A_pilot_smoke", "0" * 64)            # any other manifest: refused
        else:
            with self.assertRaises(gates.GateClosed):
                gates.require("A_pilot_smoke", MANIFEST["_sha256"])


if __name__ == "__main__":
    unittest.main()
