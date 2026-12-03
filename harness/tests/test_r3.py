"""Order 003-R3/R4 amendment tooling, adapted under Order 003-R5 to the ENACTED state.

AMENDMENT_01 is enacted: the active manifest is the amended one (NEW_SHA256_01) and the
repository ledger is migrated. The migration-tool tests below therefore run on the EXACT
pre-amendment state reconstructed from the enacted files (inverse line edits -> manifest
with OLD_SHA256_01; enacted ledger minus its migration record -> pre-migration ledger,
whose SHA-256 is pinned below), never by regenerating from the already amended manifest.
Synthetic copies only: the active manifest and the repository ledger are never modified."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest

from util import MANIFEST as NEW_ACTIVE, OLD_MANIFEST, tl
from e001a import amendment as AM, budget as B, manifest as M

OWNER = AM.OWNER_APPROVAL_01
DIRECTOR = AM.DIRECTOR_VERIFICATION_01
MANIFEST = OLD_MANIFEST            # the migration tests start from the exact pre-amendment manifest
PRE_MIGRATION_LEDGER_SHA256 = "4b898da59a720467cbfd54e78d6ca9357f0847ceb5a79e535eb316131cfaf157"  # at ca8e95f


def proposed(d):
    """The amended manifest = the ACTIVE manifest (copied, so tests may alter the copy)."""
    p = os.path.join(d, "manifest.amended.yaml")
    shutil.copy(M.DEFAULT_PATH, p)
    m = M.load(p)
    assert m["_sha256"] == AM.NEW_SHA256_01
    return m, p


def ledger_bytes(d):
    return (json.dumps(d, indent=1, sort_keys=True)).encode()


def migration_snapshot():
    """The repository ledger exactly as left by the AMENDMENT_01 migration: the active ledger
    with only the first `entries_carried` entries (Order 003-R6: later executions, e.g. Stage B,
    are append-only and must not alter the migration evidence; see Enacted)."""
    with open(B.LEDGER_PATH) as fh:
        d = json.load(fh)
    n = d["manifest_history"][0]["entries_carried"]
    d["entries"] = d["entries"][:n]
    return d


def pre_ledger(d, name="ledger.pre.json"):
    """Write the exact pre-migration ledger reconstructed from the enacted repository ledger."""
    pre = AM.pre_migration_ledger(migration_snapshot())
    p = os.path.join(d, name)
    with open(p, "wb") as fh:
        fh.write(ledger_bytes(pre))
    return p


class Amendment01(unittest.TestCase):
    def setUp(self):
        with open(B.LEDGER_PATH, "rb") as fh:
            self.repo_ledger = hashlib.sha256(fh.read()).hexdigest()
        with open(M.DEFAULT_PATH, "rb") as fh:
            self.repo_manifest = hashlib.sha256(fh.read()).hexdigest()

    def tearDown(self):
        with open(B.LEDGER_PATH, "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), self.repo_ledger)     # never touched
        with open(M.DEFAULT_PATH, "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), self.repo_manifest)

    def test_proposed_manifest_is_valid_and_budget_only(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            self.assertEqual(M.check(new), [])
            self.assertTrue(AM.budget_only_diff(MANIFEST, new))
            b = new["budget"]
            caps = {k: v["cpu_hours_max"] for k, v in b["stages"].items()}
            self.assertEqual(caps, {"A_pilot_smoke": 0.5, "B_calibration": 10, "C_dev_tuning": 4,
                                    "DE_heldout_and_oracle": 6, "F_sweep": 0})
            self.assertEqual((b["stage_caps_sum"], b["reserve_hours"], b["unallocated_hours"], b["cpu_hours_total_max"]),
                             (20.5, 0.5, 3, 24))
            self.assertEqual(new["seeds"]["heldout"]["salt_sha256"], MANIFEST["seeds"]["heldout"]["salt_sha256"])
            self.assertEqual(B.stage_cap_seconds(new, "B_calibration"), 36000.0)
            self.assertNotEqual(new["_sha256"], MANIFEST["_sha256"])

    def test_any_non_budget_change_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            new, p = proposed(d)
            with open(p) as fh:
                text = fh.read()
            for old, bad in (("min_relative_saving: 0.10", "min_relative_saving: 0.05"),
                             ("cpu_hours_total_max: 24", "cpu_hours_total_max: 30"),
                             ("unallocated_hours: 3", "unallocated_hours: 2")):
                self.assertIn(old, text)
                q = os.path.join(d, "bad.yaml")
                with open(q, "w") as fh:
                    fh.write(text.replace(old, bad, 1))
                with self.assertRaises(AM.AmendmentRefused, msg=bad):
                    AM.budget_only_diff(MANIFEST, M.load(q))

    def test_migration_on_synthetic_ledger_copy(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = pre_ledger(d, "ledger.copy.json")
            before = json.load(open(lp))["entries"]
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, "approved", DIRECTOR)          # no exact approval reference
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, OWNER, "https://example.com/x")
            h = AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)
            self.assertEqual((h["old_manifest_sha256"], h["new_manifest_sha256"]), (MANIFEST["_sha256"], new["_sha256"]))
            d2 = json.load(open(lp))
            self.assertEqual(d2["entries"], before)                                # immutable prior charges
            self.assertAlmostEqual(h["charged_cpu_s_at_migration"], sum(e["charged"] for e in before), places=5)
            with self.assertRaises(B.BudgetExceeded):
                B.Ledger(MANIFEST, lp)                                             # old manifest no longer binds
            self.assertAlmostEqual(B.Ledger(new, lp).used("A_pilot_smoke"), sum(e["charged"] for e in before))
            with self.assertRaises(B.BudgetExceeded):
                AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)              # no second / hidden rebind

    def test_migration_refuses_charges_above_amended_caps(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            p = tl(MANIFEST, d)
            led = B.Ledger(MANIFEST, p)
            led.record("f1", "F_sweep", 1.0, 0)                                    # synthetic F charge; F cap -> 0
            led.save()
            B.Ledger(MANIFEST, p).charge_external("f1", 1.0)                      # reconciled, so the cap rule is tested
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(p, MANIFEST, new, OWNER, DIRECTOR)

    def test_migration_serialized_with_runs(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            p = tl(MANIFEST, d)
            sr = B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="busy")
            old_timeout = AM.migrate_ledger.__defaults__
            try:
                import e001a.budget as BB
                orig = BB.ledger_lock.__init__.__defaults__
                BB.ledger_lock.__init__.__defaults__ = (0.2,)
                with self.assertRaises(B.LedgerBusy):
                    AM.migrate_ledger(p, MANIFEST, new, OWNER, DIRECTOR)
            finally:
                BB.ledger_lock.__init__.__defaults__ = orig
                sr.close()
            self.assertEqual(old_timeout, AM.migrate_ledger.__defaults__)


if __name__ == "__main__":
    unittest.main()


class LazyAttribution(unittest.TestCase):
    """Owner/director addendum (comment 7331769835): exact lazy attribution must reproduce
    the eager reference's rates, statuses and every decision-relevant count and bound."""
    TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
                edges=200, items=12, requests=60)
    DECISION_KEYS = ("p_material", "p_immaterial", "answerable_share", "reuse_opportunity_share")

    def _strip_log(self, res):
        return [(e["rates"], e["overrides"], tuple(e[k] for k in self.DECISION_KEYS)) for e in res.get("log", [])]

    def _assert_equivalent(self, lazy, eager):
        self.assertEqual(lazy["status"], eager["status"])
        for k in ("rates", "q_auth", "floors", "share_targets", "joint", "changed", "r_mat"):
            self.assertEqual(lazy.get(k), eager.get(k), k)
        self.assertEqual(self._strip_log(lazy), self._strip_log(eager))      # same decision path

    def test_real_calibration_synthetic_worlds(self):
        from e001a import calibrate as C
        for cell in ("P07", "P09"):
            kw = dict(worlds=2, max_iter=4, sizes=self.TINY, split="unit", salt="unit-salt-lazy")
            lazy = C.calibrate_cell(MANIFEST, cell, lazy=True, **kw)
            eager = C.calibrate_cell(MANIFEST, cell, lazy=False, **kw)
            self._assert_equivalent(lazy, eager)
            # bisection diagnostics in the lazy run are explicitly not evaluated, never zero
            final = {json.dumps(lazy.get("rates"), sort_keys=True)} if lazy.get("rates") else set()
            for e in lazy["log"]:
                if json.dumps(e["rates"], sort_keys=True) not in final:
                    self.assertEqual(e["share_insert_delete"], "not_evaluated")
                    self.assertEqual(e["share_phantom_or_time"], "not_evaluated")
            for e in eager["log"]:
                self.assertIsInstance(e["share_insert_delete"], list)

    def test_real_calibration_reaching_joint_share_and_floor_checks(self):
        # test-only loose tolerance so the real path reaches the joint, share and floor checks
        from e001a import calibrate as C
        kw = dict(worlds=2, max_iter=4, sizes=self.TINY, split="unit", salt="unit-salt-lazy", tol=0.95)
        lazy = C.calibrate_cell(MANIFEST, "P09", lazy=True, **kw)
        eager = C.calibrate_cell(MANIFEST, "P09", lazy=False, **kw)
        self.assertEqual(lazy["status"], "ok")
        self.assertIn("insert_delete_share_of_material", lazy["share_targets"])
        self._assert_equivalent(lazy, eager)
        self.assertIsInstance(lazy["joint"]["share_insert_delete"], list)       # evaluated at the joint check

    def _fake(self, scenario):
        from e001a import calibrate as C
        orig = (C.generate, C.measure_full)
        calls = []
        C.generate = lambda m, c, s, i, salt, rates=None, sizes=None, overrides=None, base_cache=None: (rates, overrides or {})

        def mf(w, m, reference=False, attribution=True):
            rates, ov = w
            calls.append(attribution)
            q = ov.get("q_auth", 0.8)
            mat = round(10000 * 0.5 * rates["r_mat"])
            base = {"intervals": 10000, "material": mat, "immaterial": round(10000 * rates["r_f"]),
                    "requests": 10000, "answerable": round(10000 * (q - 0.4)) if scenario == "repair" else 9000,
                    "reuse_opportunity": 3000, "attribution_queries": 0, "attribution_scope": 1,
                    "attribution_evaluated": int(attribution)}
            if not attribution:
                return base
            if scenario == "ambiguous":
                return dict(base, insdel_in=round(0.6 * mat), insdel_ambiguous=round(0.3 * mat),
                            insdel_out=mat - round(0.6 * mat) - round(0.3 * mat),
                            phtime_in=0, phtime_ambiguous=0, phtime_out=mat)
            return dict(base, insdel_in=round(0.7 * mat), insdel_ambiguous=0, insdel_out=mat - round(0.7 * mat),
                        phtime_in=round(0.5 * mat), phtime_ambiguous=0, phtime_out=mat - round(0.5 * mat))
        C.measure_full = mf
        self.addCleanup(lambda: (setattr(C, "generate", orig[0]), setattr(C, "measure_full", orig[1])))
        return calls

    def test_fake_paths_repair_ambiguity_failure(self):
        from e001a import calibrate as C
        for scenario, cell, expect in (("repair", "P09", "ok"), ("ambiguous", "P09", "stop_share_target_not_achieved_report_to_director"),
                                       ("plain", "P07", "ok")):
            calls = self._fake(scenario)
            lazy = C.calibrate_cell(MANIFEST, cell, worlds=2, lazy=True)
            n_lazy = list(calls)
            calls.clear()
            eager = C.calibrate_cell(MANIFEST, cell, worlds=2, lazy=False)
            self._assert_equivalent(lazy, eager)
            self.assertEqual(lazy["status"], expect, scenario)
            self.assertIn(False, n_lazy)                              # bisection skipped attribution
            self.assertNotIn(False, calls)                            # eager evaluated everything
            if scenario == "repair":
                self.assertGreater(lazy["q_auth"], 0.8)
        # failure path: r_mat never reaches the target (identical failure, identical log)
        calls = self._fake("plain")
        lazy = C.calibrate_cell(MANIFEST, "P07", worlds=2, lazy=True, tol=1e-9, max_iter=3)
        eager = C.calibrate_cell(MANIFEST, "P07", worlds=2, lazy=False, tol=1e-9, max_iter=3)
        self.assertEqual(lazy["status"], "failed_r_mat_report_to_director")
        self._assert_equivalent(lazy, eager)


class MigrationAuthority(unittest.TestCase):
    """Order 003-R4: exact references, exact hashes, reconciliation, field preservation."""

    def test_wrong_same_repo_references_refused(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = pre_ledger(d, "l.json")
            for o, r in (("https://github.com/purushpsm147/EpistemicDB/issues/1#issuecomment-1", DIRECTOR),
                         (OWNER, "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-2"),
                         (OWNER, "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-6143199344"),
                         (DIRECTOR, OWNER)):
                with self.assertRaises(AM.AmendmentRefused, msg=(o, r)):
                    AM.migrate_ledger(lp, MANIFEST, new, o, r)

    def test_wrong_manifest_hash_refused(self):
        with tempfile.TemporaryDirectory() as d:
            new, p = proposed(d)
            with open(p, "a") as fh:
                fh.write("\n# trailing comment changes the hash only\n")
            new2 = M.load(p)
            lp = pre_ledger(d, "l.json")
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new2, OWNER, DIRECTOR)

    def test_pending_external_charge_refused_under_lock(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = pre_ledger(d, "l.json")
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=lp, run_id="pending").close()
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)
            self.assertEqual(json.load(open(lp))["manifest_sha256"], MANIFEST["_sha256"])     # not rebound
            B.Ledger(MANIFEST, lp).charge_external("pending", 0.5)
            AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)

    def test_all_other_ledger_fields_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = pre_ledger(d, "l.json")
            before = json.load(open(lp))
            AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)
            after = json.load(open(lp))
            strip = lambda x: {k: v for k, v in x.items() if k not in ("manifest_sha256", "manifest_history")}
            self.assertEqual(strip(after), strip(before))
            self.assertEqual(after["manifest_sha256"], AM.NEW_SHA256_01)
            self.assertEqual(len(after["manifest_history"]), 1)


class OwnerApprovalReference(unittest.TestCase):
    def test_owner_approval_reference_accepted_and_still_needs_director(self):
        self.assertTrue(AM.REVIEW_RE.match(AM.OWNER_APPROVAL_01))
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = pre_ledger(d, "ledger.copy.json")
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, AM.OWNER_APPROVAL_01, None)     # director verification missing


class Trajectory(unittest.TestCase):
    """Order 003-R5: attempted vs unique successful cells; all charged CPU; provisional
    (unreconciled) charges labelled; failed/aborted/duplicate attempts never count as cells."""

    def _led(self, d, rows):
        p = tl(NEW_ACTIVE, d)
        led = B.Ledger(NEW_ACTIVE, p)
        for rid, cpu, cell, outcome, ext in rows:
            e = led.record(rid, "B_calibration", cpu, 0)
            if cell is not None:
                e["cell"] = cell
            if outcome is not None:
                e["outcome"] = outcome
            if ext is not None:
                e["cpu_external"] = ext
                e["charged"] = max(cpu, ext)
        led.save()
        return B.Ledger(NEW_ACTIVE, p)

    def test_all_successful_reconciled(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._led(d, [(f"b{i}", 2000.0, f"P0{i}", "ok", 2000.0) for i in range(1, 4)])
            t = B.trajectory(led, "B_calibration", 14, 36000.0, AM.PLANNING_TARGET_B_S_01)
            self.assertEqual((t["attempts"], t["unique_successful_cells"], t["used_s"]), (3, 3, 6000.0))
            self.assertEqual(t["mean_per_successful_cell_s"], 2000.0)
            self.assertEqual(t["projected_total_s"], 28000.0)
            self.assertTrue(t["advisory_over_planning_target"])          # 28,000 > 25,200 (7 h): advisory
            self.assertFalse(t["projected_over_hard_cap"])
            self.assertEqual(t["used_s_status"], "reconciled")
            self.assertIn("not a stop criterion", t["note"])

    def test_failed_aborted_duplicate_and_legacy_attempts(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._led(d, [
                ("ok1", 2000.0, "P01", "ok", 2100.0),                      # external higher: 2100 charged
                ("fail", 1500.0, "P02", "stop_oracle_disagreement", 1500.0),
                ("abort", 700.0, "P02", "aborted", 800.0),
                ("dup", 1900.0, "P01", "ok", 1900.0),                      # repeat of an already successful cell
                ("legacy", 300.0, None, None, 300.0),                      # entry without outcome (e.g. crash)
                ("ok2", 2400.0, "P03", "ok", 2400.0)])
            t = B.trajectory(led, "B_calibration", 14, 36000.0, AM.PLANNING_TARGET_B_S_01)
            self.assertEqual(t["attempts"], 6)
            self.assertEqual(t["unique_successful_cells"], 2)
            self.assertEqual(t["successful_cell_ids"], ["P01", "P03"])
            self.assertEqual(t["duplicate_successful_attempts"], ["dup"])
            self.assertEqual(sorted(t["failed_or_aborted_attempts"]), ["abort", "fail", "legacy"])
            used = 2100 + 1500 + 800 + 1900 + 300 + 2400                   # ALL charged CPU
            self.assertAlmostEqual(t["used_s"], used)
            self.assertAlmostEqual(t["mean_per_successful_cell_s"], used / 2)
            self.assertAlmostEqual(t["projected_total_s"], used + used / 2 * 12)
            self.assertTrue(t["projected_over_hard_cap"])

    def test_no_successful_cell_has_no_mean(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._led(d, [("f", 900.0, "P01", "failed_r_mat_report_to_director", 900.0)])
            t = B.trajectory(led, "B_calibration", 14, 36000.0, AM.PLANNING_TARGET_B_S_01)
            self.assertEqual(t["unique_successful_cells"], 0)
            self.assertIsNone(t["mean_per_successful_cell_s"])
            self.assertIsNone(t["projected_total_s"])
            self.assertEqual(t["used_s"], 900.0)

    def test_current_run_provisional_until_reconciled_before_next_cell(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(NEW_ACTIVE, d)
            with B.StageRun(NEW_ACTIVE, "B_calibration", d, ledger_path=p, run_id="cur") as sr:
                sr.set_outcome("P07", "ok")
                t = B.trajectory(sr.led, "B_calibration", 14, sr.cap, AM.planning_target(NEW_ACTIVE, "B_calibration"),
                                 current_run_id=sr.run_id)
            self.assertEqual(t["unique_successful_cells"], 1)
            self.assertEqual(t["used_s_status"], "provisional")
            self.assertEqual(t["provisional_runs"], ["cur"])
            self.assertTrue(t["current_run_charge_status"].startswith("provisional"))
            self.assertEqual(t["planning_target_s"], 25200.0)
            with self.assertRaises(B.PreflightFailed):                      # next cell refused until reconciled
                B.StageRun(NEW_ACTIVE, "B_calibration", d, ledger_path=p, run_id="next", require_reconciled_runs=True)
            internal = B.Ledger(NEW_ACTIVE, p).entry("cur")["cpu_internal"]
            B.Ledger(NEW_ACTIVE, p).charge_external("cur", internal + 5.0)
            t2 = B.trajectory(B.Ledger(NEW_ACTIVE, p), "B_calibration", 14, 36000.0, current_run_id="cur")
            self.assertEqual(t2["used_s_status"], "reconciled")
            self.assertEqual(t2["current_run_charge_status"], "reconciled")
            self.assertAlmostEqual(t2["used_s"], internal + 5.0)
            B.StageRun(NEW_ACTIVE, "B_calibration", d, ledger_path=p, run_id="next", require_reconciled_runs=True).close()

    def test_aborted_run_recorded_as_attempt_not_cell(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(NEW_ACTIVE, d)
            with self.assertRaises(ValueError):
                with B.StageRun(NEW_ACTIVE, "B_calibration", d, ledger_path=p, run_id="boom") as sr:
                    sr.set_outcome("P07", "ok")
                    raise ValueError("crash after the result")
            led = B.Ledger(NEW_ACTIVE, p)
            self.assertEqual(led.entry("boom")["outcome"], "aborted")
            t = B.trajectory(led, "B_calibration", 14, 36000.0)
            self.assertEqual((t["attempts"], t["unique_successful_cells"]), (1, 0))


class StageRunLockLifetime(unittest.TestCase):
    """Order 003-R5: close() inside `with` must not release the lock before __exit__'s final
    checkpoint (observed CLI path); a concurrent charge can never be overwritten."""

    def test_concurrent_charge_cannot_be_overwritten(self):
        import subprocess
        import sys
        harness = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as d:
            p = tl(NEW_ACTIVE, d)
            led = B.Ledger(NEW_ACTIVE, p)
            led.record("earlier", "A_pilot_smoke", 1.0, 0)
            led.save()
            prog = ("import sys; sys.path.insert(0, %r); from e001a import budget as B, manifest as M; "
                    "B.Ledger(M.load(), %r).charge_external('earlier', 99.0, 'concurrent', timeout=%s)")
            with B.StageRun(NEW_ACTIVE, "A_pilot_smoke", d, ledger_path=p, run_id="cli") as sr:
                sr.close()                                                 # the CLI path that used to release
                self.assertFalse(sr._lock.closed)                          # lock still held
                r = subprocess.run([sys.executable, "-c", prog % (harness, p, "0.3")], capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0)                       # concurrent charge must wait / refuse
                self.assertIn("LedgerBusy", r.stderr)
            self.assertTrue(sr._lock.closed)                               # released only after the last write
            r = subprocess.run([sys.executable, "-c", prog % (harness, p, "5")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            final = B.Ledger(NEW_ACTIVE, p)
            self.assertEqual(final.entry("earlier")["cpu_external"], 99.0)  # not overwritten by stale state
            self.assertEqual(final.entry("earlier")["charged"], 99.0)
            self.assertIsNotNone(final.entry("cli"))

    def test_write_after_release_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(NEW_ACTIVE, d)
            sr = B.StageRun(NEW_ACTIVE, "A_pilot_smoke", d, ledger_path=p, run_id="x")
            sr.close()                                                     # outside `with`: checkpoint + release
            self.assertTrue(sr._lock.closed)
            with self.assertRaises(RuntimeError):
                sr._checkpoint()

    def test_cli_has_no_close_inside_with(self):
        import inspect
        from e001a import cli
        src = inspect.getsource(cli)
        self.assertNotIn("sr.close()\n", src.replace("# no sr.close()", ""))


    def test_planning_target_only_under_enacted_manifest(self):
        self.assertIsNone(AM.planning_target(MANIFEST, "B_calibration"))   # active manifest: not enacted
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            self.assertEqual(AM.planning_target(new, "B_calibration"), 25200.0)
            self.assertIsNone(AM.planning_target(new, "C_dev_tuning"))


class EnactingPatch(unittest.TestCase):
    """Proposal kept as historical evidence; validated against the ENACTED state (Order 003-R5)
    by rebuilding it from the reconstructed exact pre-amendment state, not from the amended one."""
    REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    COMMITTED = os.path.join(REPO, "docs/research/amendments/AMENDMENT_01_ENACTING_PATCH_PROPOSAL")

    def _pre_state_root(self, d):
        root = os.path.join(d, "pre")
        for rel in ("docs/research", "harness"):
            os.makedirs(os.path.join(root, rel))
        with open(M.DEFAULT_PATH) as fh:
            mtext = AM.revert_text(fh.read())
        with open(os.path.join(self.REPO, AM.PROTOCOL_PATH_REL)) as fh:
            ptext = AM.revert_protocol_text(fh.read())
        with open(os.path.join(root, "docs/research/e001a_manifest.yaml"), "w") as fh:
            fh.write(mtext)
        with open(os.path.join(root, AM.PROTOCOL_PATH_REL), "w") as fh:
            fh.write(ptext)
        pre_ledger(os.path.join(root, "harness"), "BUDGET_LEDGER.json")
        return root

    def test_reconstructed_pre_state_is_exact(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._pre_state_root(d)
            self.assertEqual(M.load(os.path.join(root, "docs/research/e001a_manifest.yaml"))["_sha256"], AM.OLD_SHA256_01)
            with open(os.path.join(root, "harness/BUDGET_LEDGER.json"), "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), PRE_MIGRATION_LEDGER_SHA256)

    def test_proposal_rebuilt_from_pre_state_matches_committed_and_active(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._pre_state_root(d)
            out = os.path.join(d, "out")
            info = AM.build_enacting_patch(root, out)
            self.assertEqual(info["proposed_manifest_sha256"], AM.NEW_SHA256_01)
            for name in ("manifest.diff", "E001A_PROTOCOL.diff", "e001a_manifest.PROPOSED.yaml",
                         "BUDGET_LEDGER.migrated.PROPOSED.json"):
                with open(os.path.join(out, name), "rb") as a, open(os.path.join(self.COMMITTED, name), "rb") as b:
                    self.assertEqual(a.read(), b.read(), name)                       # historical proposal intact
        # enacted active manifest, and the ledger as left by the migration, are byte-identical
        # to the reviewed proposal (later appended executions are checked in Enacted)
        with open(M.DEFAULT_PATH, "rb") as a, open(os.path.join(self.COMMITTED, "e001a_manifest.PROPOSED.yaml"), "rb") as b:
            self.assertEqual(a.read(), b.read())
        with open(os.path.join(self.COMMITTED, "BUDGET_LEDGER.migrated.PROPOSED.json"), "rb") as b:
            self.assertEqual(ledger_bytes(migration_snapshot()), b.read())
        diff = open(os.path.join(self.COMMITTED, "manifest.diff")).read()
        changed = [l for l in diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        self.assertEqual(len([l for l in changed if l.startswith("-")]), 3)
        self.assertEqual(len([l for l in changed if l.startswith("+")]), 4)


class Enacted(unittest.TestCase):
    """Order 003-R5: AMENDMENT_01 enacted; exact scope, preserved evidence, gates closed."""

    def test_active_manifest_is_amended_and_budget_only(self):
        self.assertEqual(NEW_ACTIVE["_sha256"], AM.NEW_SHA256_01)
        self.assertEqual(OLD_MANIFEST["_sha256"], AM.OLD_SHA256_01)
        self.assertEqual(M.check(NEW_ACTIVE), [])
        self.assertTrue(AM.budget_only_diff(OLD_MANIFEST, NEW_ACTIVE))          # exactly the four fields
        self.assertEqual(B.stage_cap_seconds(NEW_ACTIVE, "B_calibration"), 36000.0)
        self.assertEqual(B.stage_cap_seconds(NEW_ACTIVE, "F_sweep"), 0.0)
        self.assertEqual(AM.planning_target(NEW_ACTIVE, "B_calibration"), 25200.0)

    def test_active_protocol_section_12_2_patched(self):
        p = os.path.join(EnactingPatch.REPO, AM.PROTOCOL_PATH_REL)
        text = open(p).read()
        for old, new in AM.PROTOCOL_12_2_EDITS:
            self.assertEqual(text.count(new), 1)
            self.assertNotIn(old, text)
        self.assertEqual(AM.apply_protocol_text(AM.revert_protocol_text(text)), text)

    def test_repository_ledger_migrated_with_exact_references(self):
        d = json.load(open(B.LEDGER_PATH))
        self.assertEqual(d["manifest_sha256"], AM.NEW_SHA256_01)
        self.assertEqual(len(d["manifest_history"]), 1)
        h = d["manifest_history"][0]
        self.assertEqual(h, {"old_manifest_sha256": AM.OLD_SHA256_01, "new_manifest_sha256": AM.NEW_SHA256_01,
                             "amendment": "E001A-AMENDMENT-01-BUDGET", "owner_approval": OWNER,
                             "director_verification": DIRECTOR, "charged_cpu_s_at_migration": 193.52109,
                             "entries_carried": 4})
        carried = d["entries"][:4]
        self.assertEqual([e["run_id"] for e in carried],
                         ["stageA_2026-12-01", "profiling-003R-P1", "profiling-003R-P2", "profiling-003R2-Q1"])
        self.assertAlmostEqual(sum(e["charged"] for e in carried), 193.52109, places=5)
        # executions after the migration (Order 003-R6 Stage B) are appended only: B stage,
        # new run ids, every one externally reconciled
        later = d["entries"][4:]
        self.assertTrue(all(e["stage"] == "B_calibration" for e in later))
        self.assertFalse({e["run_id"] for e in later} & {e["run_id"] for e in carried})
        self.assertTrue(all(e["cpu_external"] is not None for e in d["entries"]))
        self.assertFalse(d["pilot"]["passed"])                                   # original FAIL preserved
        led = B.Ledger(NEW_ACTIVE)                                               # opens under the amended manifest
        self.assertAlmostEqual(led.used("A_pilot_smoke"), 193.52109, places=5)
        with self.assertRaises(B.BudgetExceeded):
            B.Ledger(OLD_MANIFEST)                                               # old manifest no longer binds

    def test_enactment_not_repeatable(self):
        with self.assertRaises(AM.AmendmentRefused):
            AM.enact_01(EnactingPatch.REPO)                                      # refuses before touching anything

    def test_enact_01_on_reconstructed_pre_state(self):
        with tempfile.TemporaryDirectory() as d:
            root = EnactingPatch()._pre_state_root(d)
            r = AM.enact_01(root)
            self.assertEqual(r["new_manifest_sha256"], AM.NEW_SHA256_01)
            for rel, active in (("docs/research/e001a_manifest.yaml", M.DEFAULT_PATH),
                                (AM.PROTOCOL_PATH_REL, os.path.join(EnactingPatch.REPO, AM.PROTOCOL_PATH_REL))):
                with open(os.path.join(root, rel), "rb") as a, open(active, "rb") as b:
                    self.assertEqual(a.read(), b.read(), rel)
            with open(os.path.join(root, "harness/BUDGET_LEDGER.json"), "rb") as a:
                self.assertEqual(a.read(), ledger_bytes(migration_snapshot()))

    def test_enact_01_refusal_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = EnactingPatch()._pre_state_root(d)
            lp = os.path.join(root, "harness/BUDGET_LEDGER.json")
            led = B.Ledger(OLD_MANIFEST, lp)
            led.record("pending", "A_pilot_smoke", 1.0, 0)                       # unreconciled -> refusal
            led.save()
            snap = {rel: open(os.path.join(root, rel), "rb").read() for rel in
                    ("docs/research/e001a_manifest.yaml", AM.PROTOCOL_PATH_REL, "harness/BUDGET_LEDGER.json")}
            with self.assertRaises(AM.AmendmentRefused):
                AM.enact_01(root)
            for rel, data in snap.items():
                self.assertEqual(open(os.path.join(root, rel), "rb").read(), data, rel)

    def test_all_gates_closed_and_no_active_readiness(self):
        from e001a import gates as GT, readiness as RD
        g = json.load(open(os.path.join(os.path.dirname(B.LEDGER_PATH), "STAGE_GATES.json")))
        for st in ("A_pilot_smoke", "B_calibration", "C_dev_tuning", "D_heldout", "F_sweep"):
            self.assertIs(g[st]["open"], False)
            with self.assertRaises(GT.GateClosed):
                GT.require(st, NEW_ACTIVE["_sha256"])
        self.assertFalse(os.path.exists(RD.READINESS_PATH))
        with self.assertRaises(RD.ReadinessRefused):
            RD.require("B_calibration", NEW_ACTIVE)


class InactiveReadinessProposalB(unittest.TestCase):
    """Order 003-R5: inactive B readiness proposal bound to the amended manifest and code."""
    PATH = os.path.join(os.path.dirname(B.LEDGER_PATH), "readiness_proposals", "READINESS_B_PROPOSAL.json")

    def test_proposal_bindings_and_inactive(self):
        from e001a import readiness as RD
        rec = json.load(open(self.PATH))["B_calibration"]
        self.assertEqual(rec["status"], "proposed_inactive_requires_director_approval")
        self.assertEqual(rec["manifest_sha256"], AM.NEW_SHA256_01)
        self.assertEqual(rec["conservative_projection_s"], 24591)
        self.assertEqual(rec["cap_s"], 36000)
        self.assertLessEqual(rec["conservative_projection_s"], B.stage_cap_seconds(NEW_ACTIVE, "B_calibration"))
        self.assertEqual(rec["references"]["original_stage_a_run"], "stageA_2026-12-01")
        self.assertEqual(rec["references"]["original_stage_a_result"], "FAIL")
        self.assertEqual(rec["references"]["supplementary_check"], "S1_detector_sensitivity_fixture")
        self.assertIsNone(rec["review_id"])
        self.assertIsNone(rec["authorized_by"])
        self.assertFalse(os.path.exists(RD.READINESS_PATH))
        with self.assertRaises(RD.ReadinessRefused):                         # never usable as is
            RD.require("B_calibration", NEW_ACTIVE, path=self.PATH)

    def test_code_binding_matches_reviewed_r5_sources(self):
        # Order 003-R7: the proposal is historical (its readiness was activated, used once and
        # archived under Order 003-R6); it stays bound to the code reviewed at 8328d5d, which
        # is also the code the archived active record and the B gate were bound to
        rec = json.load(open(self.PATH))["B_calibration"]
        self.assertEqual(rec["code_sha256"], "76d4ecbd4f9f0e66bb07dcb224818b051099ace4cf36f44a96ea6d8943099736")
        arch = os.path.join(os.path.dirname(B.LEDGER_PATH), "artifacts", "stageB_2026-12-03", "activation")
        active = json.load(open(os.path.join(arch, "READINESS.json")))["B_calibration"]
        gate = json.load(open(os.path.join(arch, "STAGE_GATES.at_activation.json")))["B_calibration"]
        self.assertEqual(active["code_sha256"], rec["code_sha256"])
        self.assertEqual(gate["code_sha256"], rec["code_sha256"])
