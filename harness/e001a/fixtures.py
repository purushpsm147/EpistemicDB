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
