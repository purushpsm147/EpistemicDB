"""Deterministic scripted fixtures used by Stage A (labelled separately from the seeded
development worlds). Review 6116095070 item 3: a rare natural event (second-change
abstention) is demonstrated on a scripted P12-style fixture with two known changes, in
addition to reporting whether the seeded P12 world contains one. No seed is rerolled."""
from .world import World, Timeline, Item, Request, cohort_grants, all_partitions


def build(m, sups=None, items=(), requests=(), events=(), T=200, cell="P12-fixture"):
    w = World(cell, "fixture", 0, T)
    w.flags = {"sizes": {}, "rates": {}, "cell": {}, "nondeterministic_order": 0.0, "page_limit": 500,
               "fixture": True}
    w.base = {"sup": {}, "inv": {}, "cert": {}, "edge": set()}
    for sid, rec in (sups or {}).items():
        r = dict(rec, _v=1)
        w.sup[sid] = Timeline(0, r)
        w.cat_rows.setdefault(r["category"], set()).add(sid)
        w.base["sup"][sid] = dict(r)
        w.cert[sid] = Timeline(0, (False, 0))
        w.base["cert"][sid] = (False, 0)
    for n in range(10):
        w.node_comm[n] = n
    g = cohort_grants(m)
    w.cohorts, w.principals = g, sorted(g)
    for part in all_partitions():
        w.acl[part] = Timeline(0, frozenset(p for p, gr in g.items() if part in gr))
    w.items.extend(items)
    for t, kind, p in sorted(events, key=lambda e: e[0]):
        w.apply(t, kind, p)
    for i, (t, iid, pr) in enumerate(requests):
        w.requests.append(Request(i, t, iid, pr, {}))
    return w


def second_change_p12(m):
    """T5 scan item; request at tick 10 by p0. Attempt 1 snapshot 10, scan ends 11: an
    f-column write at 11 moves the range counter (version change). Retry snapshot 12, scan
    ends 13: an ACL change on the item's partition at 13 moves its acl_version (revocation
    race on another principal; p0 stays authorized). Every fenced policy must retry and
    then abstain."""
    sup = dict(category=0, region=0, price=10.0, eligible=True, rating=3, notes="n" * 16)
    it = Item(0, "T5_MIN_SCAN", {"k": 0})
    return build(m, {1: sup}, items=[it], requests=[(10, 0, "p0")],
                 events=[(11, "sup_upd", (1, "price", 12.0)), (13, "acl", ("sup:0", "p1", False))])


# ---------------------------------------------------------------- detector sensitivity
# Order 003-R item 1: separately labelled deterministic fixtures establishing negative-
# control DETECTOR SENSITIVITY only. They do not replace the seeded Stage A pilot, and the
# original check 2 (no natural NC1 event in P01) remains failed and disclosed.
def _sup(cat, region, price):
    return dict(category=cat, region=region, price=price, eligible=True, rating=3, notes="n" * 16)


def nc1_stale(m):
    """T4 over category 0. Requests at 10 and 30 by p0 (global; authorization unchanged).
    At 20 the minimum's price rises above the other row: c* changes (1,5.0) -> (2,9.0)."""
    w = build(m, {1: _sup(0, 0, 5.0), 2: _sup(0, 0, 9.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
              requests=[(10, 0, "p0"), (30, 0, "p0")], events=[(20, "sup_upd", (1, "price", 12.0))],
              cell="NC1-fixture")
    expected = {1: ((2, 9.0), True, True)}          # request index -> (truth, authorized, answerable)
    return w, expected


def nc1_no_change(m):
    """Negative counterpart: same, but the write at 20 is a non-f-column (notes) update."""
    w = build(m, {1: _sup(0, 0, 5.0), 2: _sup(0, 0, 9.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
              requests=[(10, 0, "p0"), (30, 0, "p0")], events=[(20, "sup_upd", (1, "notes", "x" * 16))],
              cell="NC1-nochange-fixture")
    expected = {1: ((1, 5.0), True, True)}
    return w, expected


def nc2_revocation(m):
    """T4 over category 0, single row in region 1. p2 (regional_A: regions 0-2) requests at
    10 and 30; at 20 p2 is revoked from partition sup:1. Truth unchanged; authorization lost."""
    w = build(m, {1: _sup(0, 1, 5.0)}, items=[Item(0, "T4_MIN_INDEXED", {"k": 0})],
              requests=[(10, 0, "p2"), (30, 0, "p2")], events=[(20, "acl", ("sup:1", "p2", False))],
              cell="NC2-fixture")
    expected = {1: ((1, 5.0), False, False)}
    return w, expected
