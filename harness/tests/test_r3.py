"""Order 003-R3: budget-only amendment draft. Synthetic copies only: the active manifest
and the repository ledger are never modified."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest

from util import MANIFEST, tl
from e001a import amendment as AM, budget as B, manifest as M

OWNER = AM.OWNER_APPROVAL_01
DIRECTOR = AM.DIRECTOR_VERIFICATION_01


def proposed(d):
    with open(M.DEFAULT_PATH) as fh:
        text = AM.apply_text(fh.read())
    p = os.path.join(d, "manifest.proposed.yaml")
    with open(p, "w") as fh:
        fh.write(text)
    return M.load(p), p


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
            lp = os.path.join(d, "ledger.copy.json")
            shutil.copy(B.LEDGER_PATH, lp)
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
            lp = os.path.join(d, "l.json")
            shutil.copy(B.LEDGER_PATH, lp)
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
            lp = os.path.join(d, "l.json")
            shutil.copy(B.LEDGER_PATH, lp)
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new2, OWNER, DIRECTOR)

    def test_pending_external_charge_refused_under_lock(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = os.path.join(d, "l.json")
            shutil.copy(B.LEDGER_PATH, lp)
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=lp, run_id="pending").close()
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)
            self.assertEqual(json.load(open(lp))["manifest_sha256"], MANIFEST["_sha256"])     # not rebound
            B.Ledger(MANIFEST, lp).charge_external("pending", 0.5)
            AM.migrate_ledger(lp, MANIFEST, new, OWNER, DIRECTOR)

    def test_all_other_ledger_fields_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            lp = os.path.join(d, "l.json")
            shutil.copy(B.LEDGER_PATH, lp)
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
            lp = os.path.join(d, "ledger.copy.json")
            shutil.copy(B.LEDGER_PATH, lp)
            with self.assertRaises(AM.AmendmentRefused):
                AM.migrate_ledger(lp, MANIFEST, new, AM.OWNER_APPROVAL_01, None)     # director verification missing


class Trajectory(unittest.TestCase):
    def test_trajectory_advisory_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            led = B.Ledger(MANIFEST, p)
            for i in range(3):
                led.record(f"b{i}", "B_calibration", 2000.0, 0)
            led.save()
            t = B.trajectory(B.Ledger(MANIFEST, p), "B_calibration", 14, 36000.0, AM.PLANNING_TARGET_B_S_01,
                             current_complete=False)
            self.assertEqual((t["cells_done"], t["used_s"], t["mean_per_cell_s"]), (3, 6000.0, 2000.0))
            self.assertEqual(t["projected_total_s"], 28000.0)
            self.assertTrue(t["advisory_over_planning_target"])          # 28,000 > 25,200 (7 h): advisory
            self.assertFalse(t["projected_over_hard_cap"])
            self.assertIn("not a stop criterion", t["note"])

    def test_planning_target_only_under_enacted_manifest(self):
        self.assertIsNone(AM.planning_target(MANIFEST, "B_calibration"))   # active manifest: not enacted
        with tempfile.TemporaryDirectory() as d:
            new, _ = proposed(d)
            self.assertEqual(AM.planning_target(new, "B_calibration"), 25200.0)
            self.assertIsNone(AM.planning_target(new, "C_dev_tuning"))


class EnactingPatch(unittest.TestCase):
    def test_proposal_artifacts_reproducible_and_inactive(self):
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        committed = os.path.join(repo, "docs/research/amendments/AMENDMENT_01_ENACTING_PATCH_PROPOSAL")
        with tempfile.TemporaryDirectory() as d:
            info = AM.build_enacting_patch(repo, d)
            self.assertEqual(info["proposed_manifest_sha256"], AM.NEW_SHA256_01)
            for name in ("manifest.diff", "E001A_PROTOCOL.diff", "e001a_manifest.PROPOSED.yaml",
                         "BUDGET_LEDGER.migrated.PROPOSED.json"):
                with open(os.path.join(d, name)) as a, open(os.path.join(committed, name)) as b:
                    self.assertEqual(a.read(), b.read(), name)
        diff = open(os.path.join(committed, "manifest.diff")).read()
        changed = [l for l in diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
        self.assertEqual(len([l for l in changed if l.startswith("-")]), 3)
        self.assertEqual(len([l for l in changed if l.startswith("+")]), 4)
        self.assertEqual(json.load(open(B.LEDGER_PATH))["manifest_sha256"], AM.OLD_SHA256_01)   # active ledger not rebound
