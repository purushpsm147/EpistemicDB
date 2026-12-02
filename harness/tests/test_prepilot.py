"""Pre-pilot blockers from director review 6110085453 (PR #8, head 42478d1).

Scripted micro-worlds and unit-salt worlds only (not manifest-seeded; not a Stage A run)."""
import copy
import glob
import json
import os
import tempfile
import unittest

from util import make_world, run, sup, inv, MANIFEST, OLD_MANIFEST, Item, R, tl
from e001a import budget as B, calibrate, events as EV, smoke, world as W
from e001a.engine import Engine, Ledger, Reader
from e001a.world import Request

G = "p0"
TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
            edges=200, items=12, requests=60)
RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}


def eng(w, pid):
    from e001a import manifest as M
    cfg = next(c for p, _, c in M.policy_configs(MANIFEST) if p == pid)
    return Engine(MANIFEST, w, pid, cfg)


# ------------------------------------------------------------------ blocker 1: smoke checks
class SmokeChecks(unittest.TestCase):
    def second_change_world(self):
        it = Item(0, "T5_MIN_SCAN", {"k": 0})
        # attempt 1: snapshot 10, scan ends at 11 -> change at 11; retry: snapshot 12, scan ends 13 -> change at 13
        return make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G)],
                          events=[(11, "sup_upd", (1, "price", 12.0)), (13, "sup_upd", (1, "price", 13.0))])

    def test_check9_detects_second_change_abstention(self):
        recs = run(self.second_change_world(), "B0f")
        r = recs[0]
        self.assertEqual((r["action"], r["path"], r["attempts"]), ("abstain", "fence_retry_failed", 2))
        self.assertEqual([a["fence_fail"] for a in r["attempt_trace"]], [["version"], ["version"]])
        self.assertEqual(smoke.second_change_abstentions(recs), [("B0f", 0)])

    def test_check9_not_satisfied_by_two_attempts_alone(self):
        it = Item(0, "T5_MIN_SCAN", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G)],
                       events=[(11, "sup_upd", (1, "price", 12.0))])      # one change only -> retry serves
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["attempts"], 2)
        self.assertEqual(recs[0]["action"], "serve_fresh")
        self.assertEqual(smoke.second_change_abstentions(recs), [])

    def test_check6_uses_runtime_source_trace(self):
        items = [Item(0, "T6_ABSENT_OVERDUE", {"u": 0}), Item(1, "T4_MIN_INDEXED", {"k": 0})]
        w = make_world({1: sup(0, 0, 10.0)}, invs={1: inv(0, 400)}, items=items, requests=[(10, 0, G), (12, 1, G)])
        b0f, b0 = run(w, "B0f"), run(w, "B0")
        ok, ev = smoke.check_b0f_sources(MANIFEST, b0f)
        self.assertTrue(ok, ev)
        self.assertIn("S_rel.suppliers", b0[0]["sources"])            # B0's broad read on T6
        relabelled = [dict(r, policy="B0f") for r in b0]
        self.assertFalse(smoke.check_b0f_sources(MANIFEST, relabelled)[0])

    def test_check8_runtime_double_charge_detector(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G)])
        rd = Reader(w, 10, Ledger(), MANIFEST["access_cost_qcu"], it, w.requests[0], 1, MANIFEST["read_ticks"])
        rd.cat_counter(0)
        rd.cat_counter(0)                    # snapshot-scoped: cached, charged once
        self.assertEqual(rd.double_charges, 0)
        rd._q(("probe_cat", 0, 1, None), 1.0, "S_rel.suppliers", 0.0)
        rd._q(("probe_cat", 0, 1, None), 1.0, "S_rel.suppliers", 0.0)
        self.assertEqual(rd.double_charges, 1)

    def test_check8_no_double_charge_any_policy_and_reuse_exercised(self):
        from e001a import manifest as M
        worlds = [
            make_world({1: sup(0, 0, 10.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
                       requests=[(10, 0, G), (30, 0, G)], events=[(20, "sup_upd", (1, "price", 11.0))]),
            make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 400)}, items=[Item(0, "T9_MIN_CERTIFIED", {"k": 0})],
                       requests=[(10, 0, G), (30, 0, G), (50, 0, G)], events=[(40, "cert", (1, False, 400))]),
            make_world(invs={1: inv(0, 100), 2: inv(0, 300, paid=True)}, items=[Item(0, "T6_ABSENT_OVERDUE", {"u": 0})],
                       requests=[(10, 0, G), (60, 0, G), (120, 0, G)], events=[(50, "inv_upd", (1, "paid", True))]),
        ]
        allrecs = []
        for w in worlds:
            for pid, _, cfg in M.policy_configs(MANIFEST):
                recs = Engine(MANIFEST, w, pid, cfg).run()
                allrecs += recs
        self.assertTrue(all(r["double_charges"] == 0 for r in allrecs))
        ok, ev = smoke.check_no_double_charge(allrecs)
        self.assertTrue(ok, ev)

    def test_check10_runs_counterexample_suite(self):
        ok, ev = smoke.run_counterexamples()
        self.assertTrue(ok, ev)
        self.assertIsInstance(ok, bool)


class SmokeCodePath(unittest.TestCase):
    def test_run_smoke_end_to_end_on_unit_salt_worlds(self):
        """Not Stage A: unit-salt TINY worlds. Verifies every check is a real boolean and the
        pilot measurements (units, projection, compression) are produced."""
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=tl(MANIFEST, d))
            res = smoke.run_smoke(MANIFEST, sr, sizes=TINY, salt="unit-salt")
            sr.close()
        expected = {"1_oracles_agree", "2_negative_controls", "3_ledger_sums", "4_outcome_partition",
                    "5_byte_identical", "6_b0f_allowed_sources", "7_oracle_isolation", "8_no_double_charge",
                    "9_fence_retry_abstain_fixture", "10_counterexamples_CE1_CE20"}
        self.assertEqual(set(res["checks"]), expected)
        self.assertTrue(all(isinstance(v, bool) for v in res["checks"].values()))
        for k in ("1_oracles_agree", "3_ledger_sums", "4_outcome_partition", "5_byte_identical",
                  "6_b0f_allowed_sources", "7_oracle_isolation", "10_counterexamples_CE1_CE20"):
            self.assertTrue(res["checks"][k], (k, res.get("evidence")))
        self.assertEqual(set(res["projection"]), {"B_calibration", "C_dev_tuning", "D_heldout", "F_sweep"})
        self.assertGreater(res["compression"]["ratio"], 1.0)
        self.assertGreater(res["units"]["n_auth_checks"], 0)


# ------------------------------------------------------------------ blocker 2: calibration
class FakeWorld:
    def __init__(self, rates, overrides):
        self.rates, self.overrides = rates, overrides or {}


class Calibration(unittest.TestCase):
    def _patch(self, mat, imm, ans):
        orig = (calibrate.generate, calibrate.measure_full)
        calibrate.generate = lambda m, c, s, i, salt, rates=None, sizes=None, overrides=None, base_cache=None: FakeWorld(rates, overrides)

        def mf(w, m, pool=None, attribution=True):
            q = w.overrides.get("q_auth", 0.8)
            return {"intervals": 10000, "material": round(10000 * mat(w.rates)), "immaterial": round(10000 * imm(w.rates)),
                    "requests": 10000, "answerable": round(10000 * ans(q)), "reuse_opportunity": 3000,
                    "insdel_in": 0, "insdel_ambiguous": 0, "insdel_out": 0, "phtime_in": 0, "phtime_ambiguous": 0, "phtime_out": 0}
        calibrate.measure_full = mf
        self.addCleanup(lambda: (setattr(calibrate, "generate", orig[0]), setattr(calibrate, "measure_full", orig[1])))

    def test_joint_rounded_rates_verified_against_both_targets(self):
        # r_f also moves the material rate: a joint point that misses p_material must not pass
        self._patch(lambda r: 0.5 * r["r_mat"] + 0.3 * r["r_f"], lambda r: r["r_f"], lambda q: 0.9)
        res = calibrate.calibrate_cell(MANIFEST, "P01", worlds=2)
        self.assertEqual(res["status"], "failed_joint_rounded_rates_report_to_director")

    def test_ok_with_floor_repair_raises_q_auth(self):
        self._patch(lambda r: 0.5 * r["r_mat"], lambda r: r["r_f"], lambda q: q - 0.4)
        res = calibrate.calibrate_cell(MANIFEST, "P01", worlds=2)
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["q_auth"], 0.9)
        for k in ("r_mat", "r_f", "r_nonf"):
            self.assertEqual(res["rates"][k], float(f"{res['rates'][k]:.3g}"))

    def test_floor_failure_stops_before_unsealing(self):
        self._patch(lambda r: 0.5 * r["r_mat"], lambda r: r["r_f"], lambda q: 0.3)
        res = calibrate.calibrate_cell(MANIFEST, "P01", worlds=2)
        self.assertEqual(res["status"], "stop_before_unsealing_floor_failure")
        self.assertAlmostEqual(res["q_auth"], 0.95)

    def test_measure_uses_both_evaluators(self):
        orig = R.run_oracles
        R.run_oracles = lambda w, q, stats=None, pool=None: (_ for _ in ()).throw(R.OracleDisagreement("A != B"))
        self.addCleanup(setattr, R, "run_oracles", orig)
        w = make_world({1: sup(0, 0, 10.0)}, items=[Item(0, "T2_EXIST_ANY", {"k": 0})], requests=[(10, 0, G), (20, 0, G)])
        with self.assertRaises(R.OracleDisagreement):
            calibrate.measure_full(w, MANIFEST)

    def test_budget_halts_calibration(self):
        self._patch(lambda r: 0.5 * r["r_mat"], lambda r: r["r_f"], lambda q: 0.9)
        m = copy.deepcopy(MANIFEST)
        m["budget"]["stages"]["B_calibration"]["cpu_hours_max"] = 1e-12
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(m, "B_calibration", d, ledger_path=tl(m, d))
            with self.assertRaises(B.BudgetExceeded):
                calibrate.calibrate_cell(m, "P01", stage_run=sr, worlds=2)
            self.assertTrue(os.path.exists(os.path.join(d, "B_calibration.INCOMPLETE.json")))


# ------------------------------------------------------------------ blocker 3: budget / artifacts
class Budget(unittest.TestCase):
    def test_stage_cap_halts_labels_incomplete_and_no_resume(self):
        m = copy.deepcopy(MANIFEST)
        m["budget"]["stages"]["A_pilot_smoke"]["cpu_hours_max"] = 1e-12
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(m, "A_pilot_smoke", d, ledger_path=tl(m, d))
            sum(i * i for i in range(20000))
            with self.assertRaises(B.BudgetExceeded):
                sr.check()
            with open(os.path.join(d, "A_pilot_smoke.INCOMPLETE.json")) as fh:
                mark = json.load(fh)
            self.assertFalse(mark["complete"])
            with self.assertRaises(B.BudgetExceeded):
                B.StageRun(m, "A_pilot_smoke", d, ledger_path=tl(m, d))                  # halted stage cannot silently continue
            # no borrowing: another stage's ledger is untouched
            self.assertEqual(B.Ledger(m, tl(m, d)).used("B_calibration"), 0.0)

    def test_cumulative_cpu_persists_across_invocations(self):
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=tl(MANIFEST, d))
            sum(i * i for i in range(200000))
            u1 = sr.close()
            sr2 = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=tl(MANIFEST, d))
            self.assertGreaterEqual(sr2.used(), u1)

    def test_artifact_cap(self):
        m = copy.deepcopy(MANIFEST)
        m["budget"]["artifacts"]["compressed_gb_max"] = (B.RESERVE_ARTIFACT_BYTES + 100) / 1e9   # 100 usable bytes
        with tempfile.TemporaryDirectory() as d:
            sr = B.StageRun(m, "A_pilot_smoke", d, ledger_path=tl(m, d))
            sr.write(os.path.join(d, "a.bin"), b"x" * 60)
            with self.assertRaises(B.ArtifactCapExceeded):
                sr.write(os.path.join(d, "b.bin"), b"x" * 60)
            self.assertFalse(os.path.exists(os.path.join(d, "b.bin")))

    def test_gzip_deterministic(self):
        data = B.jsonl_bytes([{"b": 1, "a": [1, 2]}] * 50)
        g1, g2 = B.gzip_bytes(data), B.gzip_bytes(data)
        self.assertEqual(g1, g2)
        self.assertEqual(g1[4:8], b"\x00\x00\x00\x00")           # mtime = 0

    def test_projection_decisions(self):
        small = {"policy_s": 1e-9, "oracle_s": 1e-9, "auth_s": 1e-9}
        # enacted AMENDMENT_01: F has a 0 h cap and is reported as dropped, never "ok"
        p_new = B.project(MANIFEST, small)
        self.assertEqual(p_new["F_sweep"]["decision"], "F_dropped_by_amendment_01")
        self.assertTrue(all(v["decision"] == "ok" for k, v in p_new.items() if k != "F_sweep"))
        self.assertEqual(p_new["B_calibration"]["cap_s"], 36000.0)
        # the F point-reduction logic itself, on the exact pre-amendment manifest (F cap 10 h)
        self.assertTrue(all(v["decision"] == "ok" for v in B.project(OLD_MANIFEST, small).values()))
        big = {"policy_s": 1e-2, "oracle_s": 1e-3, "auth_s": 1e-5}
        p = B.project(OLD_MANIFEST, big)
        self.assertTrue(p["C_dev_tuning"]["decision"].startswith("stop_before_stage"))
        self.assertTrue(p["D_heldout"]["decision"].startswith("stop_before_stage"))
        self.assertEqual(p["F_sweep"]["decision"], "drop_F_and_report")
        mid = {"policy_s": 6e-4, "oracle_s": 0.0, "auth_s": 0.0}    # F ≈ 20,880 s vs 36,000 s cap -> ok
        self.assertEqual(B.project(OLD_MANIFEST, mid)["F_sweep"]["decision"], "ok")
        mid = {"policy_s": 1.4e-3, "oracle_s": 0.0, "auth_s": 0.0}  # F ≈ 48,720 s -> cut to >= 100 points
        self.assertTrue(B.project(OLD_MANIFEST, mid)["F_sweep"]["decision"].startswith("reduce_points_to_1"))

    def test_b_c_refused_without_passed_pilot(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(B.ProjectionRefused):
                B.require_projection(MANIFEST, "B_calibration", tl(MANIFEST, d))

    def test_oracle_tempdir_removed_and_stats_split(self):
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "e001a_oracle_*")))
        w = make_world({1: sup(0, 0, 10.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})], requests=[(10, 0, G)])
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        for r in recs:
            r["config_index"] = 0
        st = {}
        R.run_oracles(w, R.build_queries(recs), stats=st)
        self.assertEqual(set(glob.glob(os.path.join(tempfile.gettempdir(), "e001a_oracle_*"))), before)
        for which in ("A", "B"):
            self.assertEqual(set(st[which]) >= {"n_value", "n_auth", "cpu_auth", "cpu_value", "cpu_total"}, True)


# ------------------------------------------------------------------ blocker 5: per-attempt oracle queries
class PerAttemptQueries(unittest.TestCase):
    def test_every_attempt_gets_an_authorization_query(self):
        it = Item(0, "T5_MIN_SCAN", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G)],
                       events=[(11, "sup_upd", (1, "price", 12.0)), (13, "sup_upd", (1, "price", 13.0))])
        recs = Engine(MANIFEST, w, "B0f", {}).run() + Engine(MANIFEST, w, "B4L", {}).run()
        for r in recs:
            r["config_index"] = 0
        qs = R.build_queries(recs)
        # per record: 2 attempt-serve queries + 1 use query + 1 terminal-abstention query; no dedup across policies
        self.assertEqual(len(qs), 8)
        self.assertEqual(len({q["qid"] for q in qs}), 8)
        R.classify(recs, R.run_oracles(w, qs))
        self.assertEqual([len(r["attempt_auth"]) for r in recs], [2, 2])

    def test_denied_attempt_is_evaluated(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 3, 10.0)}, items=[it], requests=[(10, 0, "p6")])   # restricted: no region 3
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["action"], "deny")
        self.assertEqual(recs[0]["attempt_auth"], [False])
        self.assertEqual(recs[0]["outcome"], 5)


# ------------------------------------------------------------------ blocker 6: latency + baselines
class LatencyAndBaselines(unittest.TestCase):
    def test_latency_separate_from_cu(self):
        w = make_world({1: sup(0, 0, 10.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})], requests=[(10, 0, G)])
        r = Engine(MANIFEST, w, "B0f", {}).run()[0]
        lat = MANIFEST["latency_ms"]
        self.assertGreaterEqual(r["latency_ms"], 150 * lat["decode_per_output_token"])
        led = Ledger()
        led.c = dict(r["cost"])
        led.lat_ms = 1e12
        self.assertAlmostEqual(led.total(MANIFEST["cost"]), r["cu_total"])

    def test_key_move_bumps_old_and_new_range_and_oracles_agree(self):
        items = [Item(0, "T2_EXIST_ANY", {"k": 0}), Item(1, "T2_EXIST_ANY", {"k": 1})]
        w = make_world({1: sup(0, 0, 10.0)}, items=items,
                       requests=[(10, 0, G), (12, 1, G), (30, 0, G), (32, 1, G)],
                       events=[(20, "sup_upd", (1, "category", 1))])
        self.assertEqual((w.rvc_at(("sup", 0, 0), 25), w.rvc_at(("sup", 1, 0), 25)), (1, 1))
        self.assertEqual(w.sup_rows_in_cat(0, 25), [])
        self.assertEqual([s for s, _ in w.sup_rows_in_cat(1, 25)], [1])
        for pid in ("C1", "B5", "B4L", "B0f"):
            recs = run(w, pid)
            self.assertFalse([r for r in recs if r["outcome"] in (2, 4)], pid)

    def test_generated_world_has_key_moves(self):
        w = W.generate(MANIFEST, "P05", "unit", 4, "unit-salt", rates={"r_mat": 0.05, "r_f": 0.5, "r_nonf": 0.2},
                       sizes=TINY)
        moves = [e for e in w.log if e[1] == "sup_upd" and e[2][1] == "category"]
        self.assertTrue(moves)

    def test_b6_cascade_on_t9(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 400)}, items=[it],
                       requests=[(10, 0, G), (30, 0, G), (50, 0, G)], events=[(40, "cert", (1, False, 400))])
        b6, b5 = run(w, "B6"), run(w, "B5")
        self.assertEqual((b6[1]["action"], b6[1]["path"]), ("serve_stored", "cascade_T4_then_S_api"))
        self.assertEqual(b5[1]["action"], "serve_fresh")
        self.assertEqual(b6[2]["action"], "serve_fresh")          # S_api component changed -> recompute
        self.assertFalse([r for r in b6 + b5 if r["outcome"] in (2, 4)])
        self.assertGreater(b6[0]["cost"]["cu_monitor"], 0)          # edge maintenance charged

    def test_b5_t9_empty_uses_counter_not_recompute(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0, eligible=False)}, items=[it], requests=[(10, 0, G), (30, 0, G)])
        recs = run(w, "B5")
        self.assertEqual((recs[1]["action"], recs[1]["path"]), ("serve_stored", "version"))
        self.assertEqual(recs[1]["outcome"], 1)

    def test_b5_d3_flag_traced(self):
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 400)}, items=[it], requests=[(10, 0, G), (30, 0, G)])
        w.flags["D3"] = True
        self.assertEqual(run(w, "B5")[1]["path"], "version_D3_api_unversioned")

    def test_b2_one_invalidation_message_per_entry(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 20.0)}, items=[it], requests=[(10, 0, G), (50, 0, G)],
                       events=[(20, "sup_upd", (2, "price", 21.0)), (30, "sup_upd", (2, "price", 22.0))])
        for g in ("table", "range"):
            e = Engine(MANIFEST, w, "B2", {"granularity": g})
            recs = e.run()
            self.assertAlmostEqual(recs[1]["cost"]["cu_monitor"], MANIFEST["cost"]["b2_invalidation_cu_per_write_entry"])
        # entry never requested again: settled at the horizon
        w2 = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G)],
                        events=[(20, "sup_upd", (1, "price", 11.0))])
        e = Engine(MANIFEST, w2, "B2", {"granularity": "range"})
        e.run()
        self.assertGreaterEqual(e.extra_cu, MANIFEST["cost"]["b2_invalidation_cu_per_write_entry"])

    def test_l2_fresh_recompute_reads_current_context(self):
        it = Item(0, "T2_EXIST_ANY", {"k": 0}, latent={"L2": True})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "ctx", (0, False))])
        self.assertEqual(run(w, "B0f")[1]["outcome"], 3)             # fresh: correct
        self.assertEqual(run(w, "C1")[1]["outcome"], 2)              # latent gap: validator cannot see it

    def test_l2_flips_exact_per_item_interval(self):
        m = copy.deepcopy(MANIFEST)
        w = W.generate(m, "P11", "unit", 5, "unit-salt", rates=RATES, sizes=TINY,
                       overrides={"latent_gaps": {"L1": 0.0, "L2": 1.0, "L3": 0.0}})
        ctx = [e for e in w.log if e[1] == "ctx"]
        by_item = {}
        for r in w.requests:
            by_item.setdefault(r.item_id, []).append(r.tick)
        for t, _, (iid, _) in ctx:              # every flip lies strictly inside one of its item's intervals
            ts = by_item[iid]
            self.assertTrue(any(a < t <= b for a, b in zip(ts, ts[1:])))
        self.assertEqual([e[0] for e in w.log], sorted(e[0] for e in w.log))

    def test_race_windows(self):
        items = [Item(0, "T5_MIN_SCAN", {"k": 0}), Item(1, "T4_MIN_INDEXED", {"k": 0})]
        w = make_world({1: sup(0, 0, 10.0)}, items=items)
        from e001a.rng import Rng
        sched = EV.race_schedule(w, MANIFEST, {"race_rate_per_window": 1.0}, [(0, 10, 0), (1, 10, 1)], Rng(1),
                                 {"ticks": 500})
        self.assertEqual(sorted(sched), [11, 13])                   # attempt-1 window (10,11], retry (12,13]
        self.assertEqual(w.flags["races"]["requests_with_nonempty_window"], 1)

    def test_generated_p12_races_are_acl_toggles(self):
        w = W.generate(MANIFEST, "P12", "unit", 6, "unit-salt", rates=RATES, sizes=TINY,
                       overrides={"race_rate_per_window": 1.0})
        self.assertGreater(w.flags["races"]["race_events"], 0)


if __name__ == "__main__":
    unittest.main()
