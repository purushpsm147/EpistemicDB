"""Director Order 003-R2 (review 6134398456): attribution clarifications, calibration-path
exact optimizations, readiness record and resource hardening. Synthetic only."""
import copy
import os
import tempfile
import unittest

from util import make_world, sup, inv, MANIFEST, Item, R, tl
from e001a import attribution as AT, calibrate, oracle_b, world as W

G = "p0"
TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
            edges=200, items=12, requests=60)


def pts(w, item, a, b):
    idx = AT.domain_index(AT.event_effects(w))
    return AT.attribute_interval(item, a, b, idx, lambda t: oracle_b.value_at(w, item, t), R._canon, w=w)


class AttributionClarifications(unittest.TestCase):
    def test_due_crossing_with_coincident_irrelevant_update_is_ambiguous(self):
        # invoice 1 unpaid, due 49 -> overdue from tick 50; an irrelevant notes update at 50
        w = make_world(invs={1: inv(0, 49), 2: inv(0, 400, paid=True)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})],
                       events=[(50, "inv_upd", (2, "notes", "x" * 16))])
        p = pts(w, w.items[0], 10, 60)
        self.assertEqual(p, [frozenset({"upd", "time"})])
        self.assertEqual(AT.classify(p, AT.PHANTOM_TIME_CLASS), "ambiguous")

    def test_due_crossing_with_coincident_delete(self):
        w = make_world(invs={1: inv(0, 49), 2: inv(0, 400, paid=True)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})],
                       events=[(50, "inv_del", 2)])
        p = pts(w, w.items[0], 10, 60)
        self.assertEqual(p, [frozenset({"del", "time"})])
        self.assertEqual(AT.classify(p, AT.SUP_CLASS), "ambiguous")        # del possible, time not insert/delete
        self.assertEqual(AT.classify(p, AT.PHANTOM_TIME_CLASS), "ambiguous")

    def test_time_ruled_out_when_no_due_tick_at_write(self):
        w = make_world(invs={1: inv(0, 400)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})],
                       events=[(50, "inv_upd", (1, "due_tick", 20))])          # makes it overdue by a write
        self.assertEqual(pts(w, w.items[0], 10, 60), [frozenset({"upd"})])

    def test_unresolved_change_without_domain_event(self):
        # T2 with an unlogged L1 extra row in another category: its eligibility flip changes c*
        it = Item(0, "T2_EXIST_ANY", {"k": 0}, latent={"L1_extra_row": 2})
        w = make_world({1: sup(0, 0, 5.0), 2: sup(1, 0, 7.0)}, items=[it],
                       events=[(30, "sup_upd", (2, "eligible", False))])
        p = pts(w, it, 10, 50)
        self.assertEqual(p, [frozenset({"unresolved"})])
        self.assertEqual(AT.classify(p, AT.SUP_CLASS), "ambiguous")          # never counted as 'out'

    def test_band_rule_inclusive_endpoints(self):
        b07, b09 = calibrate.share_band(0.5, 0.2), calibrate.share_band(0.7, 0.2)
        self.assertTrue(calibrate.in_band(0.4, 0.6, b07))
        self.assertTrue(calibrate.in_band(0.56, 0.84, b09))                   # rounding of 0.7*1.2 absorbed
        self.assertFalse(calibrate.in_band(0.39, 0.5, b07))
        self.assertFalse(calibrate.in_band(0.5, 0.61, b07))
        self.assertFalse(calibrate.in_band(0.55, 0.85, b09))

    def test_classify_lower_upper(self):
        self.assertEqual(AT.classify([frozenset({"ins"}), frozenset({"del"})], AT.SUP_CLASS), "in")
        self.assertEqual(AT.classify([frozenset({"ins"}), frozenset({"upd"})], AT.SUP_CLASS), "ambiguous")
        self.assertEqual(AT.classify([frozenset({"upd"})], AT.SUP_CLASS), "out")
        self.assertEqual(AT.classify([frozenset({"ins", "unresolved"})], AT.SUP_CLASS), "ambiguous")

    def test_floor_repair_that_changes_targets_stops(self):
        orig = (calibrate.generate, calibrate.measure_full)
        calibrate.generate = lambda m, c, s, i, salt, rates=None, sizes=None, overrides=None, base_cache=None: (rates, overrides or {})

        def mf(w, m, reference=False):
            rates, ov = w
            q = ov.get("q_auth", 0.8)
            bump = 300 if q != 0.8 else 0                 # pathological: q_auth changes materiality
            z = {k: 0 for k in ("insdel_in", "insdel_ambiguous", "insdel_out", "phtime_in", "phtime_ambiguous", "phtime_out")}
            return {"intervals": 10000, "material": round(10000 * 0.5 * rates["r_mat"]) + bump,
                    "immaterial": round(10000 * rates["r_f"]), "requests": 10000,
                    "answerable": round(10000 * (q - 0.4)), "reuse_opportunity": 3000, **z}
        calibrate.measure_full = mf
        self.addCleanup(lambda: (setattr(calibrate, "generate", orig[0]), setattr(calibrate, "measure_full", orig[1])))
        res = calibrate.calibrate_cell(MANIFEST, "P01", worlds=2)
        self.assertEqual(res["status"], "stop_floor_repair_changed_targets")


class CalibrationEquivalence(unittest.TestCase):
    """Optimized calibration path == unoptimized corrected reference (exact counts/bounds)."""

    def _cmp(self, w):
        calls = {"n": 0}
        orig = R.run_oracles

        def counting(*a, **k):
            calls["n"] += 1
            return orig(*a, **k)
        R.run_oracles = counting
        try:
            fast = calibrate.measure_full(w, MANIFEST)
            n_fast = calls["n"]
            calls["n"] = 0
            ref = calibrate.measure_full(w, MANIFEST, reference=True)
            n_ref = calls["n"]
        finally:
            R.run_oracles = orig
        for k in ref:
            if k != "attribution_queries":
                self.assertEqual(fast[k], ref[k], k)
        return fast, ref, n_fast, n_ref

    def test_scripted_same_tick_p07_world(self):
        items = [Item(0, "T6_ABSENT_OVERDUE", {"u": 0}), Item(1, "T6_ABSENT_OVERDUE", {"u": 1})]
        w = make_world(invs={1: inv(0, 49), 2: inv(0, 400, paid=True), 3: inv(1, 300)}, items=items,
                       requests=[(10, 0, G), (60, 0, G), (100, 0, G), (10, 1, G), (60, 1, G)],
                       events=[(50, "inv_del", 2), (50, "inv_ins", (4, inv(1, 20))), (50, "inv_del", 4),
                               (80, "inv_upd", (1, "paid", True))])
        w.cell_id = "P07"
        fast, ref, n_fast, n_ref = self._cmp(w)
        self.assertGreater(fast["material"], 0)
        self.assertEqual(n_fast, 2)                               # labels + one batched change-point query set
        self.assertEqual(n_ref, 1 + fast["material"])             # labels + one query set per interval

    def test_generated_high_rate_p09_world(self):
        w = W.generate(MANIFEST, "P09", "unit", 21, "unit-salt", rates={"r_mat": 1.0, "r_f": 1.0, "r_nonf": 1.0},
                       sizes=TINY)
        fast, ref, _, _ = self._cmp(w)
        self.assertGreater(fast["material"], 0)
        self.assertEqual(fast["attribution_scope"], 1)

    def test_out_of_scope_cell_has_no_attribution(self):
        w = W.generate(MANIFEST, "P01", "unit", 22, "unit-salt", rates={"r_mat": 0.5, "r_f": 0.5, "r_nonf": 0.5},
                       sizes=TINY)
        fast, _, n_fast, _ = self._cmp(w)
        self.assertEqual((fast["attribution_scope"], fast["attribution_queries"], n_fast), (0, 0, 1))

    def test_base_cache_exact_and_uncontaminated(self):
        cache = {}
        cells = ("P07", "P12")
        rates = [{"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}, {"r_mat": 1.0, "r_f": 1.0, "r_nonf": 1.0},
                 {"r_mat": 0.3, "r_f": 0.0, "r_nonf": 0.0}]
        for cell in cells:
            for r in rates + rates[:1]:                            # revisit the first rate after others
                plain = W.generate(MANIFEST, cell, "unit", 23, "unit-salt", rates=r, sizes=TINY)
                cached = W.generate(MANIFEST, cell, "unit", 23, "unit-salt", rates=r, sizes=TINY, base_cache=cache)
                self.assertEqual(W.world_state_digest(cached), W.world_state_digest(plain), (cell, r))
            q = W.generate(MANIFEST, cell, "unit", 23, "unit-salt", rates=rates[0], sizes=TINY,
                           overrides={"q_auth": 0.95}, base_cache=cache)
            qp = W.generate(MANIFEST, cell, "unit", 23, "unit-salt", rates=rates[0], sizes=TINY,
                            overrides={"q_auth": 0.95})
            self.assertEqual(W.world_state_digest(q), W.world_state_digest(qp))
        self.assertEqual(len(cache), len(cells))


if __name__ == "__main__":
    unittest.main()
