"""Director G03 core review 6116095070 (PR #8, head c1e6976): authorization and oracle
coverage, replay fidelity, receipt accounting, B2/B0, generator diagnostics, budget
enforcement. Scripted micro-worlds and unit-salt worlds only (not Stage A)."""
import copy
import json
import os
import sys
import tempfile
import unittest

from util import make_world, run, sup, inv, MANIFEST, Item, R, tl
from e001a import budget as B, calibrate, smoke, world as W, oracle_a, oracle_b
from e001a.engine import Engine, Reader, Ledger
from e001a.requests import generation_partitions

G = "p0"
TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
            edges=200, items=12, requests=60)
RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}


def both(w, queries):
    return oracle_a.evaluate(w, queries), oracle_b.evaluate(w, queries)


def q(qid, item, t, pr, origin=None):
    d = {"qid": qid, "item_id": item, "t": t, "principal": pr}
    if origin is not None:
        d["t_origin"] = origin
    return d


# ------------------------------------------------------------------ item 1
class OracleExpected(unittest.TestCase):
    """Both oracles against independently asserted expected (value, authorized, answerable)."""

    def test_stale_observed_partition_stays_in_rk(self):
        # T7 over category 0: row 1 (region 3, cheapest) is observed at tick 10, then moves to
        # category 1 at tick 20. A stored value from tick 10 still carries region 3 in R(K).
        it = Item(0, "T7_TOP3", {"k": 0})
        w = make_world({1: sup(0, 3, 5.0), 2: sup(0, 0, 10.0)}, items=[it],
                       events=[(20, "sup_upd", (1, "category", 1))])
        qs = [q("stale", 0, 30, "p6", origin=10), q("fresh", 0, 30, "p6", origin=30), q("g", 0, 30, G, origin=10)]
        for res in both(w, qs):
            self.assertEqual(res["stale"], ((2,), False, False))      # p6 cannot read region 3
            self.assertEqual(res["fresh"], ((2,), True, True))
            self.assertEqual(res["g"], ((2,), True, True))

    def test_l1_extra_row_partition_in_rk(self):
        it = Item(0, "T2_EXIST_ANY", {"k": 0}, latent={"L1_extra_row": 2})
        w = make_world({1: sup(0, 0, 5.0), 2: sup(1, 1, 7.0)}, items=[it])
        for res in both(w, [q("a", 0, 10, "p6"), q("b", 0, 10, "p2")]):
            self.assertEqual(res["a"], (True, False, False))          # region 1 not readable by p6
            self.assertEqual(res["b"], (True, True, True))

    def test_revocation_and_t6_value(self):
        it = Item(0, "T6_ABSENT_OVERDUE", {"u": 0})
        w = make_world(invs={1: inv(0, 50)}, items=[it], events=[(25, "acl", ("inv:0", "p6", False))])
        for res in both(w, [q("a", 0, 20, "p6"), q("b", 0, 30, "p6"), q("c", 0, 60, G)]):
            self.assertEqual(res["a"], (True, True, True))
            self.assertEqual(res["b"], (True, False, False))
            self.assertEqual(res["c"], (False, True, True))           # due 50 < 60, unpaid -> overdue

    def test_t3_false_unanswerable_and_t9_triple(self):
        t3, t9 = Item(0, "T3_EXIST_CERTIFIED", {"k": 0}), Item(1, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 5.0)}, certs={1: (True, 40)}, items=[t3, t9])
        for res in both(w, [q("a", 0, 30, G), q("b", 0, 50, G), q("c", 1, 30, G), q("d", 1, 50, G)]):
            self.assertEqual(res["a"], (True, True, True))
            self.assertEqual(res["b"], (False, True, False))          # negative: unanswerable (§4.3a)
            self.assertEqual(res["c"], ([1, 5.0, True], True, True) if isinstance(res["c"][0], list)
                             else ((1, 5.0, True), True, True))
            self.assertEqual(tuple(res["d"][0]), (1, 5.0, False))


class PolicyAuthorization(unittest.TestCase):
    def test_policy_keeps_observed_partition_until_receipt_replaced(self):
        # C1 on T7: stored at tick 10 with row 1 (region 3); row 1 moves away at 20 and is
        # replaced by row 3 (region 0) as cheapest. At 30, p6 must not get a value whose O
        # included region 3; the fresh derivation is region-0 only.
        it = Item(0, "T7_TOP3", {"k": 0})
        w = make_world({1: sup(0, 3, 5.0), 2: sup(0, 0, 10.0)}, items=[it],
                       requests=[(10, 0, G), (30, 0, "p6")], events=[(20, "sup_upd", (1, "category", 1))])
        recs = run(w, "C1")
        self.assertEqual(recs[1]["action"], "serve_fresh")     # validator fails (top changed) -> recompute
        self.assertEqual(recs[1]["outcome"], 3)
        self.assertFalse(recs[1]["flag_U"])

    def test_l1_generated_from_authorized_domain(self):
        w = W.generate(MANIFEST, "P11", "unit", 7, "unit-salt", rates=RATES, sizes=TINY,
                       overrides={"latent_gaps": {"L1": 1.0, "L2": 0.0, "L3": 0.0}})
        l1 = [it for it in w.items if "L1_extra_row" in it.latent]
        self.assertTrue(l1)
        for it in l1:
            region = w.base["sup"][it.latent["L1_extra_row"]]["region"]
            base_parts = generation_partitions(w, Item(it.item_id, it.template, it.params), 0)
            self.assertIn("sup:%d" % region, base_parts)

    def test_l1_restricted_principal_and_revocation(self):
        # extra row 2 (region 1) is in category 0's domain at generation; p2 (regions 0-2) is
        # authorized. After row 2 moves away and p2 loses region 1, a served value is flagged
        # unauthorized by the oracle although the policy's declared R(K) no longer includes it.
        it = Item(0, "T2_EXIST_ANY", {"k": 0}, latent={"L1_extra_row": 2})
        w = make_world({1: sup(0, 0, 5.0), 2: sup(0, 1, 7.0)}, items=[it],
                       requests=[(10, 0, "p2"), (40, 0, "p2")],
                       events=[(20, "sup_upd", (2, "category", 1)), (30, "acl", ("sup:1", "p2", False))])
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["outcome"], 3)
        self.assertEqual(recs[1]["action"], "serve_fresh")
        self.assertTrue(recs[1]["flag_U"])                     # latent coverage gap detected by the oracle
        self.assertEqual(generation_partitions(w, it, 0), {"sup:0", "sup:1"})

    def test_part_of_sup_never_uses_future_values(self):
        it = Item(0, "T1_EXIST_POINT", {"k": 0, "w": 1})
        w = make_world({1: sup(0, 2, 5.0)}, items=[it], requests=[(10, 0, G)],
                       events=[(5, "sup_del", 1), (50, "sup_ins", (9, sup(0, 4, 1.0)))])
        rd = Reader(w, 10, Ledger(), MANIFEST["access_cost_qcu"], it, w.requests[0], 1, MANIFEST["read_ticks"])
        self.assertEqual(rd.part_of_sup(1), "sup:2")           # deleted: immutable base identity
        with self.assertRaises(KeyError):
            rd.part_of_sup(9)                                  # inserted later: no snapshot/base identity


# ------------------------------------------------------------------ item 2
class ReplayAndReceipts(unittest.TestCase):
    def test_bfs_adjacency_replay_detects_redundant_edge(self):
        it = Item(0, "T8_PATH4", {"x": 0, "y": 2})
        w = make_world(edges=[(0, 1), (1, 2)], items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "edge", (0, 2, True))])      # reachable set unchanged
        b3, b4l, c1 = run(w, "B3"), run(w, "B4L"), run(w, "C1")
        self.assertEqual(b3[1]["action"], "serve_fresh")
        self.assertEqual(b4l[1]["action"], "serve_fresh")
        self.assertEqual(c1[1]["action"], "serve_stored")
        self.assertFalse([r for r in b3 + b4l + c1 if r["outcome"] in (2, 4)])

    def test_c1i_projects_f_columns_only(self):
        it = Item(0, "T5_MIN_SCAN", {"k": 0})
        notes = make_world({1: sup(0, 0, 5.0), 2: sup(0, 1, 9.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                           events=[(20, "sup_upd", (2, "notes", "x" * 16))])
        price = make_world({1: sup(0, 0, 5.0), 2: sup(0, 1, 9.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                           events=[(20, "sup_upd", (2, "price", 8.0))])
        self.assertEqual(run(notes, "C1i")[1]["action"], "serve_stored")
        self.assertEqual(run(notes, "B4L")[1]["action"], "serve_fresh")
        self.assertEqual(run(price, "C1i")[1]["action"], "serve_fresh")

    def test_receipt_charge_scales_with_persisted_rows(self):
        it = Item(0, "T5_MIN_SCAN", {"k": 0})
        small = make_world({1: sup(0, 0, 5.0)}, items=[it], requests=[(10, 0, G)])
        big = make_world({i: sup(0, i % 5, 5.0 + i) for i in range(1, 41)}, items=[it], requests=[(10, 0, G)])
        per = MANIFEST["cost"]["receipt_write_cu_per_field"]
        s_b3, b_b3 = (Engine(MANIFEST, x, "B3", {}).run()[0]["cost"]["cu_receipt"] for x in (small, big))
        self.assertAlmostEqual((b_b3 - s_b3) / per, 39 * 8 + 4, delta=4)   # 8 scalars/row (+ R(K) partitions)
        s_b1, b_b1 = (Engine(MANIFEST, x, "B1", {"tau": 10}).run()[0]["cost"]["cu_receipt"] for x in (small, big))
        self.assertLess(b_b1, b_b3 / 10)
        e = Engine(MANIFEST, big, "B1", {"tau": 10})
        e.run()
        entry = e.visible(0, 10 ** 6)
        self.assertIsNone(entry.O)                               # cheap policy does not keep O

    def test_b2_no_hidden_api_feed(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 5.0)}, certs={1: (True, 400)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "cert", (1, False, 400))])    # early revocation
        recs = run(w, "B2", {"granularity": "table"})
        self.assertEqual(recs[1]["action"], "serve_stored")      # cannot see the certification change
        self.assertEqual(recs[1]["outcome"], 2)                  # empirical-only for T9
        self.assertEqual(recs[1]["cost"]["cu_monitor"], 0.0)
        w2 = make_world({1: sup(0, 0, 5.0), 2: sup(0, 1, 9.0)}, certs={1: (True, 400)}, items=[it],
                        requests=[(10, 0, G), (30, 0, G)], events=[(20, "sup_upd", (2, "price", 8.0))])
        r2 = run(w2, "B2", {"granularity": "table"})
        self.assertGreater(r2[1]["cost"]["cu_monitor"], 0.0)     # relational monitoring charged

    def test_b0_broad_rows_from_snapshot(self):
        it = Item(0, "T6_ABSENT_OVERDUE", {"u": 0})
        sups = {i: sup(i % 3, i % 5, 5.0) for i in range(1, 31)}
        w = make_world(sups, invs={1: inv(0, 400)}, items=[it], requests=[(10, 0, "p2")])
        b0 = Engine(MANIFEST, w, "B0", {}).run()[0]
        b0f = Engine(MANIFEST, w, "B0f", {}).run()[0]
        rows = sum(1 for r in sups.values() if r["region"] in (0, 1, 2))
        self.assertAlmostEqual(b0["cost"]["qcu_read"] - b0f["cost"]["qcu_read"],
                               MANIFEST["access_cost_qcu"]["scan_per_row"] * rows)
        self.assertEqual(w.count_sup_in_regions({0, 1, 2}, 10), rows)

    def test_no_entry_visible_from_the_future(self):
        # T3 sequential API search: request at 10 stores late (several API calls); request at 12
        # must not see that entry.
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        sups = {i: sup(0, 0, float(i)) for i in range(1, 6)}
        certs = {i: (False, 0) for i in range(1, 5)}
        certs[5] = (True, 400)
        w = make_world(sups, certs=certs, items=[it], requests=[(10, 0, G), (12, 0, G)])
        recs = run(w, "C1")
        self.assertGreater(recs[0]["t_serve"], 12)
        self.assertNotEqual(recs[1]["action"], "serve_stored")
        e = Engine(MANIFEST, w, "C1", {})
        e.run()
        self.assertIsNone(e.visible(0, 12))


# ------------------------------------------------------------------ item 3
class Diagnostics(unittest.TestCase):
    def test_reuse_opportunity_only_answerable(self):
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 5.0)}, certs={1: (False, 0)}, items=[it],
                       requests=[(10, 0, G), (20, 0, G), (30, 0, G)])
        f = calibrate.measure_full(w, MANIFEST)
        self.assertEqual((f["answerable"], f["reuse_opportunity"]), (0, 0))

    def test_material_cause_classification(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 5.0)}, items=[it], requests=[(10, 0, G), (30, 0, G), (50, 0, G)],
                       events=[(20, "sup_ins", (2, sup(0, 0, 1.0))), (40, "sup_upd", (2, "price", 9.0))])
        w.cell_id = "P09"                       # attribution is scoped to the P07/P09 cells
        f = calibrate.measure_full(w, MANIFEST)
        self.assertEqual(f["material"], 2)
        self.assertEqual((f["insdel_in"], f["insdel_out"]), (1, 1))        # insert; then a price update
        self.assertEqual((f["phtime_in"], f["phtime_out"]), (1, 1))

    def test_share_target_not_achieved_stops(self):
        orig = (calibrate.generate, calibrate.measure_full)
        calibrate.generate = lambda m, c, s, i, salt, rates=None, sizes=None, overrides=None, base_cache=None: rates
        calibrate.measure_full = lambda r, m, pool=None, attribution=True: {"intervals": 10000, "material": round(10000 * 0.5 * r["r_mat"]),
                                               "immaterial": round(10000 * r["r_f"]), "requests": 10000,
                                               "answerable": 9000, "reuse_opportunity": 3000,
                                               "insdel_in": round(1000 * r["r_mat"]), "insdel_ambiguous": 0,
                                               "insdel_out": 0, "phtime_in": 0, "phtime_ambiguous": 0,
                                               "phtime_out": 0}
        self.addCleanup(lambda: (setattr(calibrate, "generate", orig[0]), setattr(calibrate, "measure_full", orig[1])))
        res = calibrate.calibrate_cell(MANIFEST, "P09", worlds=2)
        self.assertEqual(res["status"], "stop_share_target_not_achieved_report_to_director")
        self.assertIn("insert_delete_share_of_material", res["share_targets"])

    def test_check9_scripted_fixture_all_fenced_policies(self):
        ok, per = smoke.fixture_second_change(MANIFEST)
        self.assertTrue(ok, per)
        self.assertNotIn("NC1", per)
        self.assertEqual(len(per), 14)

    def test_race_overlap_report(self):
        from e001a.fixtures import second_change_p12
        from e001a import manifest as M
        w = second_change_p12(MANIFEST)
        w.flags["races"] = {"race_ticks": [(11, 0), (13, 0), (100, 0)]}
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        rep = smoke.race_overlap(w, recs)
        self.assertEqual(rep, {"race_events": 3, "races_overlapping_an_attempt": 2,
                               "overlapped_attempts": 2, "overlapped_attempts_fence_failed": 2})


# ------------------------------------------------------------------ item 4
class BudgetGuard(unittest.TestCase):
    def test_child_killed_at_remaining_cpu(self):
        m = copy.deepcopy(MANIFEST)
        with tempfile.TemporaryDirectory() as d:
            m["budget"]["stages"]["A_pilot_smoke"]["cpu_hours_max"] = (B.cpu_seconds() + 0.6) / 3600.0
            with self.assertRaises(B.BudgetExceeded):
                with B.StageRun(m, "A_pilot_smoke", d, ledger_path=tl(m, d)):   # remaining ≈ 0.5 s
                    B.run_child([sys.executable, "-c", "while True: pass"])
            self.assertTrue(os.path.exists(os.path.join(d, "A_pilot_smoke.INCOMPLETE.json")))
            self.assertTrue(B.Ledger(m, tl(m, d)).d["halted"].get("A_pilot_smoke"))

    def test_any_exception_persists_and_labels_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                with B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=tl(MANIFEST, d)):
                    sum(i * i for i in range(100000))
                    raise RuntimeError("boom")
            led = B.Ledger(MANIFEST, tl(MANIFEST, d))
            self.assertGreater(led.used("A_pilot_smoke"), 0.0)
            with open(os.path.join(d, "A_pilot_smoke.INCOMPLETE.json")) as fh:
                self.assertIn("boom", json.load(fh)["reason"])

    def test_process_guard_armed_and_restored(self):
        import resource
        before = resource.getrlimit(resource.RLIMIT_CPU)
        with tempfile.TemporaryDirectory() as d:
            with B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=tl(MANIFEST, d)):
                soft, _ = resource.getrlimit(resource.RLIMIT_CPU)
                self.assertNotEqual(soft, resource.RLIM_INFINITY)
        self.assertEqual(resource.getrlimit(resource.RLIMIT_CPU), before)

    def test_artifact_cap_is_cumulative_across_executions(self):
        m = copy.deepcopy(MANIFEST)
        m["budget"]["artifacts"]["compressed_gb_max"] = (B.RESERVE_ARTIFACT_BYTES + 1000) / 1e9
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as d2:
            led = tl(m, d)
            sr = B.StageRun(m, "A_pilot_smoke", d, ledger_path=led, run_id="r1")
            sr.write(os.path.join(d, "a.bin"), b"y" * 600)
            sr.close()
            sr2 = B.StageRun(m, "A_pilot_smoke", d2, ledger_path=led, run_id="r2")   # fresh directory
            with self.assertRaises(B.ArtifactCapExceeded):
                sr2.write(os.path.join(d2, "b.bin"), b"y" * 600)

    def test_projection_counts_actual_queries(self):
        self.assertEqual(B.AUTH_CHECKS["C_dev_tuning"], 14 * 20 * 1000 * 29 * 4 * 2)
        self.assertEqual(B.B_RUNS_PER_CELL, 32)
        u = {"policy_s": 1e-6, "oracle_s": 1e-6, "auth_s": 1e-6}
        p = B.project(MANIFEST, u)
        self.assertAlmostEqual(p["D_heldout"]["projected_s"],
                               (12.6e6 + 100.8e6 * 2 + 14 * 60 * 1000 * 15 * 8) * 1e-6, places=3)

    def test_queries_per_request_bounded_by_projection(self):
        from e001a.fixtures import second_change_p12
        w = second_change_p12(MANIFEST)
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        for r in recs:
            r["config_index"] = 0
        self.assertLessEqual(len(R.build_queries(recs)), B.AUTH_PER_REQUEST * len(recs))


if __name__ == "__main__":
    unittest.main()
