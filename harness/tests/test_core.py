"""Manifest cross-reference, seeds/salt, ledger, determinism and isolation tests."""
import hashlib
import json
import os
import subprocess
import sys
import unittest

from util import make_world, run, sup, inv, MANIFEST, Item, R
from e001a import manifest as M, seeds as S, world as W
from e001a.engine import Ledger, Engine
from e001a.rng import Rng

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
            edges=150, items=12, requests=60)
RATES = {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}


class ManifestChecks(unittest.TestCase):
    def test_real_manifest_cross_references_clean(self):
        self.assertEqual(M.check(MANIFEST), [])

    def test_detects_unresolved_template_reference(self):
        import copy
        m = copy.deepcopy(MANIFEST)
        m["cells"]["P05"]["templates"] = ["T4_MIN_INDEXED", "T7_TOPK3"]
        self.assertTrue(any("T7_TOPK3" in e for e in M.check(m)))

    def test_detects_missing_charged_expiry(self):
        import copy
        m = copy.deepcopy(MANIFEST)
        m["receipt_fields"]["B1"] = ["value"]
        self.assertTrue(any("B1" in e for e in M.check(m)))

    def test_counts(self):
        self.assertEqual(sum(1 for _ in M.policy_configs(MANIFEST)), 29)
        self.assertEqual(len({p for p, _, _ in M.policy_configs(MANIFEST)}), 15)


class SeedsAndSalt(unittest.TestCase):
    def test_seed_encoding_matches_spec(self):
        msg = "E001a|items|P10|dev|0007|dev-public"
        exp = int.from_bytes(hashlib.sha256(msg.encode()).digest()[:8], "big")
        self.assertEqual(S.stream_seed("items", "P10c", "dev", 7, "dev-public"), exp)

    def test_control_pairing(self):
        for st in ("base", "items", "events", "requests"):
            self.assertEqual(S.stream_seed(st, "P10c", "dev", 3, "x"), S.stream_seed(st, "P10", "dev", 3, "x"))
        self.assertNotEqual(S.stream_seed("gaps", "P10c", "dev", 3, "x"), S.stream_seed("gaps", "P10", "dev", 3, "x"))
        self.assertEqual(S.stream_seed("base", "P01", "dev", 3, "x"), S.stream_seed("base", "P03", "dev", 3, "x"))

    def test_heldout_salt_never_public(self):
        with self.assertRaises(PermissionError):
            S.public_salt("heldout")

    def test_salt_verification(self):
        raw = bytes(range(32))
        c = hashlib.sha256(raw).hexdigest()
        self.assertEqual(S.verify_heldout_salt(raw, c), raw.hex())
        with self.assertRaises(ValueError):
            S.verify_heldout_salt(raw[:31], c)
        with self.assertRaises(ValueError):
            S.verify_heldout_salt(bytes(32), c)

    def test_manifest_commitment_recorded(self):
        self.assertEqual(MANIFEST["seeds"]["heldout"]["salt_sha256"],
                         "cbb1b4a379a4c4c8bf2c0fb2cf3979550c3cb495f11c4bf64a74935f17d728f7")

    def test_rng_platform_stable(self):
        r = Rng(42)
        self.assertEqual([r.next_u64() for _ in range(3)],
                         [13679457532755275413, 2949826092126892291, 5139283748462763858])


class Ledger_(unittest.TestCase):
    def test_components_sum_to_total(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 1, 12.0)}, items=[it], requests=[(10, 0, "p0"), (20, 0, "p0")])
        eng = Engine(MANIFEST, w, "C1", {})
        recs = eng.run()
        c = MANIFEST["cost"]
        for r in recs:
            led = Ledger()
            led.c = dict(r["cost"])
            self.assertAlmostEqual(led.total(c), r["cu_total"], places=9)

    def test_cache_write_replaces_uncached_price(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, "p0"), (20, 0, "p0")])
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        prefix = MANIFEST["tokens"]["stable_prefix"]
        self.assertEqual(recs[0]["cost"]["tok_write"], prefix)
        self.assertEqual(recs[0]["cost"]["tok_cached"], 0)
        self.assertEqual(recs[1]["cost"]["tok_cached"], prefix)   # within cache TTL
        self.assertEqual(recs[1]["cost"]["tok_write"], 0)
        # uncached tokens never include the prefix (no double count)
        self.assertLess(recs[0]["cost"]["tok_uncached"], prefix)

    def test_abstain_charges_incurred_work(self):
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (False, 0)}, items=[it], requests=[(10, 0, "p0")])
        recs = Engine(MANIFEST, w, "B0f", {}).run()
        self.assertEqual(recs[0]["action"], "abstain")
        self.assertGreater(recs[0]["cu_total"], 0)   # addendum 3: work on abstained requests is charged

    def test_expiry_field_charged_for_reuse_policies(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, "p0")])
        for pid in M.REUSE_POLICIES:
            cfg = next(c for p, _, c in M.policy_configs(MANIFEST) if p == pid)
            recs = Engine(MANIFEST, w, pid, cfg).run()
            self.assertGreater(recs[0]["cost"]["cu_receipt"], 0, pid)

    def test_replay_result_reuse_no_double_query(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, "p0"), (30, 0, "p0")],
                       events=[(20, "sup_upd", (1, "price", 11.0))])
        recs = Engine(MANIFEST, w, "B4L", {}).run()
        probe = MANIFEST["access_cost_qcu"]["indexed_probe_base"] + MANIFEST["access_cost_qcu"]["indexed_probe_per_row"]
        # second request: one replay probe (reused by recompute) + membership + counters, not two probes
        self.assertEqual(recs[1]["action"], "serve_fresh")
        self.assertLess(recs[1]["cost"]["qcu_read"], 2 * probe + 2 + 3)


class Determinism(unittest.TestCase):
    def test_generation_and_runs_byte_identical(self):
        w1 = W.generate(MANIFEST, "P05", "unit", 1, "unit-salt", rates=RATES, sizes=TINY)
        w2 = W.generate(MANIFEST, "P05", "unit", 1, "unit-salt", rates=RATES, sizes=TINY)
        self.assertEqual(W.world_fingerprint(w1), W.world_fingerprint(w2))
        r1, _ = R.run_policies(MANIFEST, w1)
        r2, _ = R.run_policies(MANIFEST, w2)
        self.assertEqual(R.records_digest(r1), R.records_digest(r2))

    def test_oracle_evaluators_agree_on_generated_world(self):
        w = W.generate(MANIFEST, "P12", "unit", 2, "unit-salt", rates=RATES, sizes=TINY)
        recs, _ = R.run_policies(MANIFEST, w, selection={("C1", 0), ("NC2", 0)})
        R.run_oracles(w, R.build_queries(recs))   # raises OracleDisagreement otherwise

    def test_negative_controls_detect_on_generated_world(self):
        w = W.generate(MANIFEST, "P05", "unit", 3, "unit-salt", rates={"r_mat": 0.15, "r_f": 0.2, "r_nonf": 0.2},
                       sizes=TINY)
        recs, _ = R.run_policies(MANIFEST, w, selection={("NC1", 0)})
        R.classify(recs, R.run_oracles(w, R.build_queries(recs)))
        self.assertTrue(any(r["outcome"] == 2 for r in recs))


class Isolation(unittest.TestCase):
    def test_engine_never_imports_oracles(self):
        code = ("import sys; sys.path.insert(0, %r); import e001a.engine, e001a.runner, e001a.templates; "
                "print(any(m in sys.modules for m in ('e001a.oracle_a','e001a.oracle_b')))" % HARNESS)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, "False")


if __name__ == "__main__":
    unittest.main()
