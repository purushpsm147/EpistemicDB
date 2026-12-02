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

OWNER = "https://github.com/purushpsm147/EpistemicDB/issues/1#issuecomment-1"
DIRECTOR = "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-2"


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
