"""Deterministic counterexamples CE-1..CE-20 (protocol Appendix E + addendum)."""
import unittest

from util import make_world, run, sup, inv, MANIFEST, Item
from e001a import analysis as A
from e001a import oracle_a, oracle_b

G = "p0"          # global principal
RA = "p2"         # regional-A (communities 0-4)
RS = "p6"         # restricted (community 0 only, no API)


def outcomes(recs):
    return [r["outcome"] for r in recs]


class CounterExamples(unittest.TestCase):
    def test_ce01_boolean_existential_witness_not_scored(self):
        # T3: a certified is witness; cheaper certified b inserted later; stored true still correct.
        sups = {1: sup(0, 0, 10.0), 2: sup(0, 1, 20.0)}
        certs = {1: (True, 10_000), 2: (False, 0)}
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        evs = [(20, "sup_ins", (3, sup(0, 2, 5.0))), (20, "cert", (3, True, 10_000))]
        w = make_world(sups, certs=certs, items=[it], requests=[(10, 0, G), (30, 0, G)], events=evs)
        recs = run(w, "C1")
        self.assertEqual(recs[1]["action"], "serve_stored")
        self.assertEqual(recs[1]["outcome"], 1)

    def test_ce02_shorter_path_does_not_invalidate_true(self):
        edges = [(1, 2), (2, 3), (3, 4), (4, 5)]
        it = Item(0, "T8_PATH4", {"x": 1, "y": 5})
        w = make_world(edges=edges, items=[it], requests=[(10, 0, G), (30, 0, G)], events=[(20, "edge", (1, 5, True))])
        recs = run(w, "C1")
        self.assertIn(recs[1]["outcome"], (1, 3))
        self.assertNotIn(recs[1]["outcome"], (2, 4))

    def test_ce03_t3_false_abstains_for_every_policy(self):
        sups = {1: sup(0, 0, 10.0)}
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        for pid in ("B0", "B0f", "B3", "C1", "B1"):
            w = make_world(sups, certs={1: (False, 0)}, items=[it], requests=[(10, 0, G)])
            recs = run(w, pid)
            self.assertEqual(recs[0]["action"], "abstain", pid)
            self.assertEqual(recs[0]["outcome"], 5, pid)   # oracle: unanswerable under primary regime

    def test_ce04_t6_due_crossing_without_writes(self):
        it = Item(0, "T6_ABSENT_OVERDUE", {"u": 3})
        for pid in ("B3", "B4L", "B5", "C1"):
            w = make_world(invs={1: inv(3, 100)}, items=[it], requests=[(50, 0, G), (120, 0, G)])
            recs = run(w, pid)
            self.assertEqual(recs[0]["value"], True)
            self.assertEqual(recs[1]["action"], "serve_fresh", pid)
            self.assertEqual(recs[1]["value"], False, pid)
            self.assertEqual(recs[1]["outcome"], 3, pid)

    def test_ce05_t9_cert_expiry_forces_recompute(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 40)}, items=[it], requests=[(10, 0, G), (50, 0, G)])
        recs = run(w, "B5")
        self.assertEqual(recs[1]["action"], "serve_fresh")
        self.assertEqual(recs[1]["value"], [1, 10.0, False] if isinstance(recs[1]["value"], list) else (1, 10.0, False))
        self.assertEqual(recs[1]["outcome"], 3)

    def test_ce06_write_between_v0_and_fence(self):
        # T3 fresh derivation takes scan(1) + 2 API calls (2 ticks each); a category write lands mid-window.
        sups = {1: sup(0, 0, 10.0), 2: sup(0, 1, 11.0)}
        certs = {1: (False, 0), 2: (True, 10_000)}
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        w = make_world(sups, certs=certs, items=[it], requests=[(10, 0, G)],
                       events=[(12, "sup_upd", (2, "price", 12.0))])
        recs = run(w, "B0f")
        self.assertNotIn(recs[0]["outcome"], (2, 4))
        self.assertTrue(recs[0]["attempts"] == 2 or recs[0]["action"] == "abstain")

    def test_ce07_requester_independent_domain_denies_restricted(self):
        # nodes 0..99, 10 per community; path from 1 (com 0) reaches 35 (com 3)
        edges = [(1, 35), (35, 36)]
        it = Item(0, "T8_PATH4", {"x": 1, "y": 36})
        w = make_world(edges=edges, items=[it], requests=[(10, 0, RS)])
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["action"], "deny")
        self.assertEqual(recs[0]["outcome"], 5)

    def test_ce08_newly_reachable_community_forces_denial(self):
        edges = [(1, 2), (2, 3)]
        it = Item(0, "T8_PATH4", {"x": 1, "y": 3})
        w = make_world(edges=edges, items=[it], requests=[(10, 0, RA), (30, 0, RA)],
                       events=[(20, "edge", (2, 75, True))])   # community 7, outside regional-A
        recs = run(w, "C1")
        self.assertIn(recs[0]["action"], ("serve_fresh",))
        self.assertEqual(recs[1]["action"], "deny")
        self.assertEqual(recs[1]["outcome"], 5)

    def test_ce09_new_partition_in_category(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0, eligible=False)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "sup_ins", (2, sup(0, 4, 9.0)))])
        recs = run(w, "C1")
        self.assertIsNone(recs[0]["value"])
        self.assertEqual(recs[1]["action"], "serve_fresh")
        self.assertEqual(recs[1]["outcome"], 3)

    def test_ce10_top3_with_fewer_than_three(self):
        it = Item(0, "T7_TOP3", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 11.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "sup_ins", (3, sup(0, 0, 12.0)))])
        recs = run(w, "C1")
        self.assertEqual(list(recs[0]["value"]), [1, 2])
        self.assertEqual(list(recs[1]["value"]), [1, 2, 3])
        self.assertEqual(recs[1]["outcome"], 3)

    def test_ce11_t6_fresh_true_served_at_equality(self):
        it = Item(0, "T6_ABSENT_OVERDUE", {"u": 3})
        w = make_world(invs={1: inv(3, 100)}, items=[it], requests=[(99, 0, G), (100, 0, G)])
        recs = run(w, "C1")
        self.assertEqual((recs[0]["action"], recs[0]["t_serve"], recs[0]["value"]), ("serve_fresh", 100, True))
        self.assertEqual(recs[0]["outcome"], 3)
        self.assertEqual(recs[1]["action"], "serve_fresh")   # stored not reused at t >= e
        self.assertEqual(recs[1]["outcome"], 3)

    def test_ce12_witness_flip_immaterial_and_not_served(self):
        it = Item(0, "T2_EXIST_ANY", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 20.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "sup_upd", (1, "eligible", False))])
        recs = run(w, "C1")
        self.assertEqual(recs[1]["value"], True)
        self.assertEqual(recs[1]["outcome"], 1)
        self.assertNotIn("witness", recs[1])

    def test_ce13_cert_revoked_before_expiry(self):
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        mk = lambda: make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 500)}, items=[it],
                                requests=[(10, 0, G), (40, 0, G)], events=[(30, "cert", (1, False, 500))])
        b1 = run(mk(), "B1", {"tau": 500})
        self.assertEqual(b1[1]["outcome"], 2)            # empirical-only path serves stale true
        c1 = run(mk(), "C1")
        self.assertNotIn(c1[1]["outcome"], (2, 4))
        self.assertEqual(c1[1]["action"], "abstain")     # re-search finds none -> negative unfenceable

    def test_ce14_s2_dev_filter(self):
        ok = {"o": [0, 10, 0, 5, 0, 0, 0], "U": 0}
        none = {"o": [0, 0, 0, 5, 0, 0, 0], "U": 0}
        self.assertTrue(A.s2_dev_filter([ok] * 18 + [none] * 2))
        self.assertFalse(A.s2_dev_filter([ok] * 16 + [none] * 4))
        bad = {"o": [0, 10, 1, 5, 0, 0, 0], "U": 0}
        self.assertFalse(A.s2_dev_filter([ok] * 19 + [bad]))

    def test_ce15_oracle_auth_per_principal(self):
        it = Item(0, "T1_EXIST_POINT", {"k": 0, "w": 1})
        w = make_world({1: sup(0, 3, 10.0)}, items=[it])
        qs = [{"qid": "a", "item_id": 0, "t": 5, "principal": G}, {"qid": "b", "item_id": 0, "t": 5, "principal": RS}]
        for ev in (oracle_a.evaluate, oracle_b.evaluate):
            res = ev(w, qs)
            self.assertTrue(res["a"][1])
            self.assertFalse(res["b"][1])

    def test_ce16_t6_no_unpaid_infinite_expiry(self):
        it = Item(0, "T6_ABSENT_OVERDUE", {"u": 3})
        w = make_world(invs={1: inv(3, 100, paid=True)}, items=[it], requests=[(10, 0, G), (450, 0, G)])
        recs = run(w, "C1")
        self.assertEqual(recs[1]["action"], "serve_stored")
        self.assertEqual(recs[1]["outcome"], 1)

    def test_ce17_t3_strict_expiry_fresh(self):
        # API call issued at t=11 completes at t=13 == expiry -> invalid (strict)
        it = Item(0, "T3_EXIST_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 13)}, items=[it], requests=[(10, 0, G)])
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["action"], "abstain")
        self.assertNotIn(recs[0]["outcome"], (2, 4))

    def test_ce18_t9_expired_cert_fresh_negative_serves(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (True, 50)}, items=[it], requests=[(60, 0, G)])
        recs = run(w, "B0f")
        self.assertEqual(recs[0]["action"], "serve_fresh")
        self.assertEqual(list(recs[0]["value"]), [1, 10.0, False])
        self.assertEqual(recs[0]["outcome"], 3)

    def test_ce19_t9_renewed_cert_detected_by_api_recheck(self):
        it = Item(0, "T9_MIN_CERTIFIED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, certs={1: (False, 0)}, items=[it], requests=[(10, 0, G), (90, 0, G)],
                       events=[(80, "cert", (1, True, 1000))])
        recs = run(w, "C1")
        self.assertEqual(list(recs[0]["value"]), [1, 10.0, False])
        self.assertEqual(recs[1]["action"], "serve_fresh")
        self.assertEqual(list(recs[1]["value"]), [1, 10.0, True])
        self.assertEqual(recs[1]["outcome"], 3)

    def test_ce20_c3_fast_path_empirical_unsafe(self):
        it = Item(0, "T4_MIN_INDEXED", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                       events=[(20, "sup_ins", (2, sup(0, 0, 5.0)))])
        recs = run(w, "C3")
        self.assertEqual(recs[1]["path"], "C3_fast_C2")
        self.assertEqual(recs[1]["outcome"], 2)
        c1 = run(make_world({1: sup(0, 0, 10.0)}, items=[it], requests=[(10, 0, G), (30, 0, G)],
                            events=[(20, "sup_ins", (2, sup(0, 0, 5.0)))]), "C1")
        self.assertEqual(c1[1]["outcome"], 3)


if __name__ == "__main__":
    unittest.main()
