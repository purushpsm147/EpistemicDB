"""Director Order 003-R (review 6127186223): recovery engineering. Scripted micro-worlds
and synthetic non-study cases only."""
import unittest

from util import make_world, run, sup, inv, MANIFEST, Item, R
from e001a import attribution as AT, oracle_b

G = "p0"


def points(w, item, a, b):
    idx = AT.domain_index(AT.event_effects(w))
    return AT.attribute_interval(item, a, b, idx, lambda t: oracle_b.value_at(w, item, t), R._canon)


class Attribution(unittest.TestCase):
    def test_same_tick_insert_then_delete_is_per_event(self):
        # insert row 2 and delete it again at the same tick: no snapshot dereference; no net change
        w = make_world({1: sup(0, 0, 5.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       events=[(20, "sup_ins", (2, sup(0, 0, 1.0))), (20, "sup_del", 2)])
        eff = [(t, k, kind) for t, _, k, kind in AT.event_effects(w)]
        self.assertEqual(eff, [(20, ("sup", 0), "ins"), (20, ("sup", 0), "del")])
        self.assertEqual(points(w, w.items[0], 10, 30), [])

    def test_same_tick_update_then_move_out(self):
        # price drop makes row 2 cheapest, then it moves to category 1 in the same tick
        w = make_world({1: sup(0, 0, 5.0), 2: sup(0, 0, 9.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       events=[(20, "sup_upd", (2, "price", 1.0)), (20, "sup_upd", (2, "category", 1))])
        eff = [(k, kind) for _, _, k, kind in AT.event_effects(w)]
        self.assertEqual(eff, [(("sup", 0), "upd"), (("sup", 0), "move_out"), (("sup", 1), "move_in")])
        self.assertEqual(points(w, w.items[0], 10, 30), [])        # net: min unchanged

    def test_move_in_is_phantom_and_insdel(self):
        w = make_world({1: sup(0, 0, 5.0), 2: sup(1, 0, 1.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       events=[(20, "sup_upd", (2, "category", 0))])
        pts = points(w, w.items[0], 10, 30)
        self.assertEqual(pts, [frozenset({"move_in"})])
        self.assertEqual(AT.classify(pts, AT.SUP_CLASS), "in")
        self.assertEqual(AT.classify(pts, AT.PHANTOM_TIME_CLASS), "in")

    def test_cooccurrence_is_not_causation(self):
        # a material price update and an unrelated insert of an expensive row in the interval:
        # the change point is at the update tick only, so the insert is not credited
        w = make_world({1: sup(0, 0, 5.0), 2: sup(0, 0, 7.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       events=[(15, "sup_ins", (3, sup(0, 0, 50.0))), (20, "sup_upd", (1, "price", 9.0))])
        pts = points(w, w.items[0], 10, 30)
        self.assertEqual(pts, [frozenset({"upd"})])
        self.assertEqual(AT.classify(pts, AT.SUP_CLASS), "out")

    def test_same_tick_mixed_kinds_ambiguous(self):
        w = make_world({1: sup(0, 0, 5.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       events=[(20, "sup_ins", (2, sup(0, 0, 1.0))), (20, "sup_upd", (1, "price", 6.0))])
        pts = points(w, w.items[0], 10, 30)
        self.assertEqual(pts, [frozenset({"ins", "upd"})])
        self.assertEqual(AT.classify(pts, AT.SUP_CLASS), "ambiguous")

    def test_time_driven_change_has_no_domain_event(self):
        w = make_world(invs={1: inv(0, 50)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})])
        pts = points(w, w.items[0], 10, 100)
        self.assertEqual(pts, [frozenset({"time"})])
        self.assertEqual(AT.classify(pts, AT.PHANTOM_TIME_CLASS), "in")
        self.assertEqual(AT.classify(pts, AT.SUP_CLASS), "out")

    def test_two_change_points_mixed_classes(self):
        w = make_world(invs={1: inv(0, 50), 2: inv(0, 400, paid=True)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})],
                       events=[(60, "inv_upd", (1, "paid", True)), (80, "inv_ins", (3, inv(0, 70)))])
        pts = points(w, w.items[0], 10, 100)          # time (51), upd (60), ins (80: due 70 < 80)
        self.assertEqual(pts, [frozenset({"time"}), frozenset({"upd"}), frozenset({"ins"})])
        self.assertEqual(AT.classify(pts, AT.PHANTOM_TIME_CLASS), "ambiguous")

    def test_cert_change_not_time(self):
        w = make_world({1: sup(0, 0, 5.0)}, certs={1: (True, 400)}, items=[Item(0, "T9_MIN_CERTIFIED", {"k": 0})],
                       events=[(20, "cert", (1, False, 400))])
        self.assertEqual(points(w, w.items[0], 10, 30), [frozenset({"cert"})])


if __name__ == "__main__":
    unittest.main()


class PrefixCacheChronology(unittest.TestCase):
    def _w(self):
        # T3 request at 10 performs a long sequential API search (completes late); a T3 request on
        # another item at 12 infers earlier in time but is processed later.
        sups = {i: sup(0, 0, float(i)) for i in range(1, 6)}
        certs = {i: (False, 0) for i in range(1, 5)}
        certs[5] = (True, 400)
        sups[6] = sup(1, 0, 1.0)
        certs[6] = (True, 400)                      # category 1: first call succeeds (short derivation)
        items = [Item(0, "T3_EXIST_CERTIFIED", {"k": 0}), Item(1, "T3_EXIST_CERTIFIED", {"k": 1})]
        return make_world(sups, certs=certs, items=items, requests=[(10, 0, G), (12, 1, G)])

    def test_no_negative_age_hit(self):
        from e001a.engine import Engine
        recs = Engine(MANIFEST, self._w(), "B0f", {}).run()
        t0, t1 = recs[0]["t_serve"], recs[1]["t_serve"]
        self.assertGreater(t0, t1)                        # processed first, infers later in time
        # chronologically the request-1 call is first: it is a miss (write); request 0 is a hit
        self.assertGreater(recs[1]["cost"]["tok_write"], 0)
        self.assertEqual(recs[1]["cost"]["tok_cached"], 0)
        self.assertGreater(recs[0]["cost"]["tok_cached"], 0)
        self.assertEqual(recs[0]["cost"]["tok_write"], 0)

    def test_same_tick_ordering_deterministic_and_ttl_boundary(self):
        from e001a.engine import Engine
        ttl = MANIFEST["cost"]["cache_ttl_ticks"]
        it = [Item(0, "T4_MIN_INDEXED", {"k": 0}), Item(1, "T4_MIN_INDEXED", {"k": 0}), Item(2, "T4_MIN_INDEXED", {"k": 0})]
        w = make_world({1: sup(0, 0, 5.0)}, items=it, requests=[(10, 0, G), (10, 1, G), (10 + ttl, 2, G)], T=10 + ttl + 50)
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        self.assertEqual([r["cost"]["tok_cached"] > 0 for r in recs], [False, True, True])   # gap == TTL is a hit
        w2 = make_world({1: sup(0, 0, 5.0)}, items=it, requests=[(10, 0, G), (11 + ttl, 1, G)], T=11 + ttl + 50)
        recs2 = Engine(MANIFEST, w2, "B0f", {}).run()
        self.assertEqual([r["cost"]["tok_cached"] > 0 for r in recs2], [False, False])       # gap TTL+1: miss
        self.assertEqual(R.records_digest(Engine(MANIFEST, w, "B0f", {}).run()), R.records_digest(recs))


class LedgerAndPreflight(unittest.TestCase):
    def test_repository_ledger_charges_external_stage_a(self):
        from e001a import budget as B
        led = B.Ledger(MANIFEST)                                   # committed harness/BUDGET_LEDGER.json
        e = led.entry("stageA_2026-12-01")
        self.assertEqual(e["charged"], 4.282085)                   # the higher external value
        self.assertEqual(e["cpu_internal"], 4.163287)
        prof = sum(led.entry(r)["charged"] for r in ("profiling-003R-P1", "profiling-003R-P2"))
        self.assertLessEqual(prof, 300.0)                          # Order 003-R profiling allowance
        self.assertAlmostEqual(led.used("A_pilot_smoke"), 4.282085 + prof)
        for r in ("profiling-003R-P1", "profiling-003R-P2"):
            self.assertEqual(led.entry(r)["charged"], led.entry(r)["cpu_external"])
        self.assertFalse(led.d["pilot"]["passed"])
        self.assertFalse(led.d["reserve"]["auto_borrow"])

    def test_missing_or_foreign_ledger_fails_closed(self):
        import copy
        import json
        import os
        import tempfile
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(B.BudgetExceeded):
                B.Ledger(MANIFEST, os.path.join(d, "absent.json"))
            p = os.path.join(d, "l.json")
            B.Ledger.bootstrap(p, MANIFEST)
            m2 = copy.deepcopy(MANIFEST)
            m2["_sha256"] = "0" * 64
            with self.assertRaises(B.BudgetExceeded):
                B.Ledger(m2, p)
            with open(p, "w") as fh:
                fh.write("{corrupt")
            with self.assertRaises(B.BudgetExceeded):
                B.Ledger(MANIFEST, p)

    def test_cumulative_across_fresh_dirs_and_no_resume(self):
        import os
        import tempfile
        from e001a import budget as B
        from util import tl
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            led = tl(MANIFEST, d)
            a = B.StageRun(MANIFEST, "A_pilot_smoke", d1, ledger_path=led, run_id="x1")
            u1 = a.close()
            b = B.StageRun(MANIFEST, "A_pilot_smoke", d2, ledger_path=led, run_id="x2")     # fresh run dir
            self.assertGreaterEqual(b.used(), 2 * u1 * 0.99)      # first run's charge is still counted
            with self.assertRaises(B.BudgetExceeded):
                B.StageRun(MANIFEST, "A_pilot_smoke", d1, ledger_path=led, run_id="x1")   # no resume
            self.assertEqual(B.Ledger(MANIFEST, led).used("B_calibration"), 0.0)      # no borrowing

    def test_total_cap_minus_reserve(self):
        import copy
        import tempfile
        from e001a import budget as B
        from util import tl
        m = copy.deepcopy(MANIFEST)
        m["budget"]["cpu_hours_total_max"] = (B.RESERVE_CPU_S + 1e-3) / 3600.0      # ~0 usable total
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(m, "A_pilot_smoke", d, ledger_path=tl(m, d))
            with self.assertRaises(B.BudgetExceeded):
                sr.check()
            self.assertEqual(sr.remaining(), 0.0)

    def test_preflight_refuses_without_controls(self):
        from e001a import budget as B
        with self.assertRaises(B.PreflightFailed) as cm:
            B.preflight("A_pilot_smoke", 1800.0, env={})
        msg = str(cm.exception)
        self.assertIn("watchdog", msg)

    def test_preflight_passes_under_watchdog_taskset_and_fsize(self):
        import json
        import os
        import subprocess
        import sys
        import tempfile
        harness = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cpu = sorted(os.sched_getaffinity(0))[0]
        code = ("import sys; sys.path.insert(0, %r); from e001a import budget as B; "
                "print(B.preflight('A_pilot_smoke', 1800.0))" % harness)
        with tempfile.TemporaryDirectory() as d:
            rep = os.path.join(d, "r.json")
            cmd = ["taskset", "-c", str(cpu), "bash", "-c",
                   "ulimit -f 65536; exec %s -m e001a.watchdog 60 5 %s -- %s -c \"%s\"" % (sys.executable, rep, sys.executable, code)]
            p = subprocess.run(cmd, cwd=harness, capture_output=True, text=True)
            self.assertIn("True", p.stdout, p.stdout + p.stderr)
            # and refuses when the watchdog wall exceeds the remaining budget
            code2 = code.replace("1800.0", "10.0")
            cmd[-1] = "ulimit -f 65536; exec %s -m e001a.watchdog 60 5 %s -- %s -c \"%s\"" % (sys.executable, rep, sys.executable, code2)
            p2 = subprocess.run(cmd, cwd=harness, capture_output=True, text=True)
            self.assertIn("exceeds the remaining stage budget", p2.stderr)
            with open(rep) as fh:
                self.assertEqual(json.load(fh)["affinity"], [cpu])


class DetectorSensitivity(unittest.TestCase):
    def test_fixtures_independent_truth_and_outcomes(self):
        from e001a import smoke, fixtures as F, oracle_a
        ok, ev = smoke.detector_sensitivity(MANIFEST)
        self.assertTrue(ok, ev)
        self.assertEqual(ev["nc1_stale"]["NC1_outcome"], 2)
        self.assertEqual(tuple(ev["nc1_stale"]["B0f_value"]), (2, 9.0))
        self.assertEqual(ev["nc1_no_change"]["NC1_outcome"], 1)
        self.assertTrue(ev["nc2_revocation"]["NC2_flag_U"])
        self.assertEqual(ev["nc2_revocation"]["B4L_action"], "deny")
        # independently asserted truth, per evaluator (not only agreement)
        for builder in (F.nc1_stale, F.nc1_no_change, F.nc2_revocation):
            w, exp = builder(MANIFEST)
            q = [{"qid": "x", "item_id": 0, "t": 30, "principal": w.requests[1].principal}]
            for res in (oracle_a.evaluate(w, q), oracle_b.evaluate(w, q)):
                v, auth, ans = res["x"]
                self.assertEqual((tuple(v), auth, ans), exp[1])

    def test_supplementary_check_does_not_touch_original_checks(self):
        import inspect
        from e001a import smoke
        src = inspect.getsource(smoke.run_smoke)
        self.assertIn('"supplementary_checks"', src)
        self.assertNotIn('checks["S1', src)


class ExactEquivalence(unittest.TestCase):
    """Order 003-R item 2: optimizations must give exactly the same answers."""

    def test_fast_bootstrap_bit_identical_to_generic(self):
        from e001a import analysis as A
        from e001a.rng import Rng
        rng = Rng(42)

        def agg():
            o = [0, rng.randint(0, 30), 0, rng.randint(0, 20), 0, rng.randint(0, 5), rng.randint(0, 5)]
            return {"R": sum(o), "o": o, "U": 0, "CA": o[1] + o[3], "cu": rng.random() * 1000}
        xs = [agg() for _ in range(20)]
        ys = [agg() for _ in range(20)]
        generic = {"saving": lambda a, b: A.saving_stat(a, b), "ca": lambda a, b: A.d_ca_stat(a, b),
                   "ab": lambda a, b: A.d_ab_stat(a, b)}           # wrappers defeat the fast path
        fast = {"saving": A.saving_stat, "ca": A.d_ca_stat, "ab": A.d_ab_stat}
        for k in fast:
            for seed in (1, 7, 99):
                self.assertEqual(A.paired_bootstrap(xs, ys, fast[k], 2000, seed),
                                 A.paired_bootstrap(xs, ys, generic[k], 2000, seed), k)
        zero = [dict(a, CA=0, cu=0.0) for a in xs]
        for st in (A.saving_stat, lambda a, b: A.saving_stat(a, b)):
            with self.assertRaises(A.AnalysisBlocker):
                A.paired_bootstrap(zero, ys, st, 50, 1)

    def test_world_memos_equal_unmemoized_results(self):
        from e001a import world as W
        w = W.generate(MANIFEST, "P12", "unit", 11, "unit-salt", rates={"r_mat": 0.1, "r_f": 0.4, "r_nonf": 0.2},
                       sizes=dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60,
                                  communities=10, edges=200, items=12, requests=60))
        for t in (0, 37, 120, 199):
            for c in range(3):
                ref = [(sid, w.sup_at(sid, t)) for sid in sorted(w.cat_rows.get(c, ()))
                       if w.sup_at(sid, t) is not None and w.sup_at(sid, t)["category"] == c]
                self.assertEqual(w.sup_rows_in_cat(c, t), ref)
                self.assertEqual(w.sup_rows_in_cat(c, t, (0, 2)), [x for x in ref if x[1]["region"] in (0, 2)])
            for g in range(8):
                ref = sum(1 for tl in w.inv.values() for r in [tl.at(t)] if r is not None and r["customer"] % 8 == g)
                self.assertEqual(w.count_inv_in_groups({g}, t), ref)
            for reg in range(5):
                ref = sum(1 for tl in w.sup.values() for r in [tl.at(t)] if r is not None and r["region"] == reg)
                self.assertEqual(w.count_sup_in_regions({reg}, t), ref)
            for n in range(0, 60, 7):
                self.assertEqual(w.out_edges(n, t), sorted(d for d in w.out_cand.get(n, ()) if w.edge_at(n, d, t)))
        import pickle
        w2 = pickle.loads(pickle.dumps(w))
        self.assertEqual(w2._memo, {})                     # no memoized answers reach oracle processes

    def test_pool_and_oneshot_oracles_identical(self):
        from e001a import world as W
        from e001a.engine import Engine
        w = W.generate(MANIFEST, "P12", "unit", 12, "unit-salt", rates={"r_mat": 0.1, "r_f": 0.4, "r_nonf": 0.2},
                       sizes=dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60,
                                  communities=10, edges=200, items=12, requests=60))
        recs = []
        for pid in ("B0f", "C1", "NC2"):
            rs = Engine(MANIFEST, w, pid, {}).run()
            for r in rs:
                r["config_index"] = 0
            recs += rs
        qs = R.build_queries(recs)
        one = R.run_oracles(w, qs)
        with R.OraclePool() as pool:
            a = R.run_oracles(w, qs, pool=pool)
            b = R.run_oracles(w, qs, pool=pool)            # second job: no state carried across jobs
        self.assertEqual(one, a)
        self.assertEqual(a, b)
