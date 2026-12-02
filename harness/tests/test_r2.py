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

        def mf(w, m, reference=False, attribution=True):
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


class Readiness(unittest.TestCase):
    URL = "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-{}"

    def _rec(self, **over):
        from e001a import readiness as RD
        rec = {"status": "approved", "review_id": 123, "authorized_by": self.URL.format(123),
               "repo": "purushpsm147/EpistemicDB", "pr": 8, "reviewed_head": "a" * 40,
               "stage": "B_calibration", "manifest_sha256": MANIFEST["_sha256"], "code_sha256": RD.code_sha256(),
               "references": {"original_stage_a_run": "stageA_2026-12-01", "original_stage_a_result": "FAIL",
                              "supplementary_check": "S1_detector_sensitivity_fixture"},
               "conservative_projection_s": 1000.0}
        rec.update(over)
        return rec

    def _gate(self, **over):
        from e001a import readiness as RD
        g = {"open": False, "readiness_review_id": 123, "reviewed_head": "a" * 40, "code_sha256": RD.code_sha256(),
             "manifest_sha256": MANIFEST["_sha256"], "authorized_by": self.URL.format(123)}
        g.update(over)
        return g

    def _write(self, d, rec, gate_rid=123, raw=None, gate=None):
        import json
        p = os.path.join(d, "READINESS.json")
        with open(p, "w") as fh:
            fh.write(raw if raw is not None else json.dumps({"B_calibration": rec}))
        g = os.path.join(d, "GATES.json")
        with open(g, "w") as fh:
            json.dump({"B_calibration": gate if gate is not None else self._gate(readiness_review_id=gate_rid)}, fh)
        return p, g

    def test_valid_record_accepted_and_every_mismatch_refused(self):
        from e001a import readiness as RD
        with tempfile.TemporaryDirectory() as d:
            p, g = self._write(d, self._rec())
            self.assertEqual(RD.require("B_calibration", MANIFEST, p, g)["status"], "approved")
            bad = [dict(status="proposed"),
                   dict(authorized_by="https://github.com/evil/EpistemicDB/pull/8#pullrequestreview-123"),
                   dict(authorized_by="https://github.com/purushpsm147/EpistemicDB/pull/9#pullrequestreview-123"),
                   dict(authorized_by="x https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-123"),
                   dict(authorized_by=self.URL.format(124)), dict(review_id=True), dict(review_id="123"),
                   dict(repo="other/repo"), dict(pr=9), dict(pr=True), dict(reviewed_head="abc"),
                   dict(reviewed_head="G" * 40), dict(stage="C_dev_tuning"), dict(manifest_sha256="0" * 64),
                   dict(code_sha256="1" * 64),
                   dict(references={"original_stage_a_run": "stageA_2026-12-01", "original_stage_a_result": "PASS",
                                    "supplementary_check": "S1_detector_sensitivity_fixture"}),
                   dict(references=[]), dict(conservative_projection_s=99999.0), dict(conservative_projection_s=None),
                   dict(conservative_projection_s=True), dict(conservative_projection_s=float("nan")),
                   dict(conservative_projection_s=float("inf")), dict(conservative_projection_s=-5.0),
                   dict(conservative_projection_s=0)]
            for over in bad:
                p, g = self._write(d, self._rec(**over))
                with self.assertRaises(RD.ReadinessRefused, msg=str(over)):
                    RD.require("B_calibration", MANIFEST, p, g)
            p, g = self._write(d, self._rec(), gate_rid=999)          # gate not tied to this review
            with self.assertRaises(RD.ReadinessRefused):
                RD.require("B_calibration", MANIFEST, p, g)
            for over in (dict(reviewed_head="b" * 40), dict(code_sha256="2" * 64), dict(manifest_sha256="3" * 64),
                         dict(authorized_by=self.URL.format(999)), dict(reviewed_head=None), dict(code_sha256="")):
                p, g = self._write(d, self._rec(), gate=self._gate(**over))      # Order 003-R4 gate binding
                with self.assertRaises(RD.ReadinessRefused, msg=str(over)):
                    RD.require("B_calibration", MANIFEST, p, g)
            for raw in ("[]", '{"B_calibration": 5}', '{"B_calibration": {"review_id": {}}}', "{", ""):
                p, g = self._write(d, None, raw=raw)
                with self.assertRaises(RD.ReadinessRefused, msg=raw):
                    RD.require("B_calibration", MANIFEST, p, g)
            with self.assertRaises(RD.ReadinessRefused):
                RD.require("B_calibration", MANIFEST, os.path.join(d, "missing.json"), g)
            p, g = self._write(d, self._rec())
            with self.assertRaises(RD.ReadinessRefused):
                RD.require("C_dev_tuning", MANIFEST, p, g)                # no record for C

    def test_repository_has_no_active_readiness_and_pilot_flag_untouched(self):
        from e001a import readiness as RD, budget as B, gates
        self.assertFalse(os.path.exists(RD.READINESS_PATH))
        self.assertFalse(B.Ledger(MANIFEST).d["pilot"]["passed"])
        self.assertFalse(any(v.get("open") for k, v in gates.load().items() if isinstance(v, dict)))
        with self.assertRaises(RD.ReadinessRefused):
            RD.require("B_calibration", MANIFEST)


class ResourceHardening(unittest.TestCase):
    def test_bootstrap_refuses_overwrite(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            with self.assertRaises(B.BudgetExceeded):
                B.Ledger.bootstrap(p, MANIFEST)

    def test_parallel_execution_on_one_ledger_refused(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as d2:
            p = tl(MANIFEST, d)
            a = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="p1")
            with self.assertRaises(B.BudgetExceeded):
                B.StageRun(MANIFEST, "A_pilot_smoke", d2, ledger_path=p, run_id="p2")
            a.close()
            B.StageRun(MANIFEST, "A_pilot_smoke", d2, ledger_path=p, run_id="p2").close()

    def test_unreconciled_run_blocks_next_invocation(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="u1").close()
            with self.assertRaises(B.PreflightFailed):
                B.require_reconciled(B.Ledger(MANIFEST, p))
            B.Ledger(MANIFEST, p).charge_external("u1", 1.0)
            B.require_reconciled(B.Ledger(MANIFEST, p))

    def test_preflight_counts_grace_and_finalization(self):
        from e001a import budget as B
        env = {"E001A_WATCHDOG_WALL_S": "100", "E001A_WATCHDOG_PID": str(os.getppid()), "E001A_WATCHDOG_GRACE_S": "5",
               "E001A_RUN_ID_FILE": "/dev/null"}
        with self.assertRaises(B.PreflightFailed) as cm:
            B.preflight("A_pilot_smoke", 120.0, env=env)        # 100 + 5 + 30 > 120
        self.assertIn("finalization", str(cm.exception))

    def test_cli_refuses_alternate_ledger_for_gated_stage(self):
        import subprocess
        import sys
        harness = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            code = ("import sys; sys.path.insert(0, %r); from e001a import cli, gates; "
                    "gates.require = lambda *a, **k: True; cli.main(['--ledger', %r, 'smoke', '--out', %r])" % (harness, p, d))
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
            self.assertIn("no alternate ledger", r.stderr)

    def test_watchdog_reconciles_external_charge(self):
        import json
        import subprocess
        import sys
        harness = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            code = ("import sys; sys.path.insert(0, %r); from e001a import manifest as M, budget as B; "
                    "m = M.load(M.DEFAULT_PATH); sr = B.StageRun(m, 'A_pilot_smoke', %r, ledger_path=%r, run_id='w1'); "
                    "sum(i*i for i in range(300000)); sr.close()" % (harness, d, p))
            rep = os.path.join(d, "wd.json")
            subprocess.run([sys.executable, "-m", "e001a.watchdog", "60", "5", rep, "--", sys.executable, "-c", code],
                           cwd=harness, check=True, capture_output=True)
            with open(rep) as fh:
                self.assertEqual(json.load(fh)["external_charge"]["run_id"], "w1")
            e = __import__("e001a.budget", fromlist=["x"]).Ledger(MANIFEST, p).entry("w1")
            self.assertIsNotNone(e["cpu_external"])
            self.assertEqual(e["charged"], max(e["cpu_internal"], e["cpu_external"]))


class LedgerConcurrency(unittest.TestCase):
    """Order 003-R3 correction 2: lock before authoritative read; serialized mutations."""

    def test_stale_instance_cannot_lose_a_charge(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            for rid in ("r1", "r2"):
                B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id=rid).close()
            stale1, stale2 = B.Ledger(MANIFEST, p), B.Ledger(MANIFEST, p)   # both loaded before any charge
            stale1.charge_external("r1", 5.0)
            stale2.charge_external("r2", 7.0)                               # must not overwrite r1's charge
            fresh = B.Ledger(MANIFEST, p)
            self.assertEqual((fresh.entry("r1")["cpu_external"], fresh.entry("r2")["cpu_external"]), (5.0, 7.0))

    def test_charge_waits_for_or_refuses_a_running_execution(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="old").close()
            sr = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="new")   # holds the lock
            with self.assertRaises(B.LedgerBusy):
                B.Ledger(MANIFEST, p).charge_external("old", 1.0, timeout=0.2)
            sr.close()
            self.assertEqual(B.Ledger(MANIFEST, p).charge_external("old", 1.0)["cpu_external"], 1.0)

    def test_reconciliation_checked_under_the_run_lock(self):
        from e001a import budget as B
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="u").close()
            with self.assertRaises(B.PreflightFailed):
                B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="v", require_reconciled_runs=True)
            # the refused run released the lock and left no entry
            self.assertIsNone(B.Ledger(MANIFEST, p).entry("v"))
            B.Ledger(MANIFEST, p).charge_external("u", 2.0)
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="v", require_reconciled_runs=True).close()

    def test_parallel_processes_charging_lose_nothing(self):
        import subprocess
        import sys
        from e001a import budget as B
        harness = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            ids = [f"q{i}" for i in range(6)]
            for rid in ids:
                B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id=rid).close()
            code = ("import sys; sys.path.insert(0, %r); from e001a import manifest as M, budget as B; "
                    "m = M.load(M.DEFAULT_PATH); B.Ledger(m, %r).charge_external(sys.argv[1], float(sys.argv[2]))" % (harness, p))
            procs = [subprocess.Popen([sys.executable, "-c", code, rid, str(i + 1)]) for i, rid in enumerate(ids)]
            self.assertEqual([pr.wait() for pr in procs], [0] * len(ids))
            led = B.Ledger(MANIFEST, p)
            self.assertEqual([led.entry(r)["cpu_external"] for r in ids], [float(i + 1) for i in range(len(ids))])


class GateOpenSemantics(unittest.TestCase):
    """Order 003-R4: explicit boolean open and a non-empty matching manifest hash."""

    def test_gate_require_strict(self):
        from e001a import gates
        h = MANIFEST["_sha256"]
        ok = {"B_calibration": {"open": True, "manifest_sha256": h}}
        self.assertTrue(gates.require("B_calibration", h, gates=ok))
        for bad in ({"open": "true", "manifest_sha256": h}, {"open": 1, "manifest_sha256": h},
                    {"open": True}, {"open": True, "manifest_sha256": ""}, {"open": True, "manifest_sha256": None},
                    {"open": True, "manifest_sha256": "0" * 64}, "open", None):
            with self.assertRaises(gates.GateClosed, msg=str(bad)):
                gates.require("B_calibration", h, gates={"B_calibration": bad})
        with self.assertRaises(gates.GateClosed):
            gates.require("B_calibration", h, gates=[])
