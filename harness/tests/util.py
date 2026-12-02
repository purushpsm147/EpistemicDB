"""Micro-world builder for scripted counterexample tests (not manifest-seeded worlds;
running these is not a Stage A pilot)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e001a import manifest as M  # noqa: E402
from e001a.world import World, Timeline, Item, Request, cohort_grants, all_partitions  # noqa: E402
from e001a.engine import Engine  # noqa: E402
from e001a import runner as R  # noqa: E402

MANIFEST = M.load()          # the ACTIVE (amended, E001A-AMENDMENT-01) manifest


def _old_manifest():
    """The exact pre-amendment manifest, reconstructed from the active text by the inverse
    of the reviewed line edits; its SHA-256 must be OLD_SHA256_01 (verified in test_r3)."""
    import atexit
    import shutil
    import tempfile
    from e001a import amendment as AM
    d = tempfile.mkdtemp(prefix="e001a-old-manifest-")
    atexit.register(shutil.rmtree, d, True)
    p = os.path.join(d, "e001a_manifest.yaml")
    with open(M.DEFAULT_PATH) as fh:
        text = AM.revert_text(fh.read())
    with open(p, "w") as fh:
        fh.write(text)
    return M.load(p), p


OLD_MANIFEST, OLD_MANIFEST_PATH = _old_manifest()


def sup(cat, region, price, eligible=True):
    return dict(category=cat, region=region, price=price, eligible=eligible, rating=3, notes="n" * 16)


def inv(cust, due, paid=False):
    return dict(customer=cust, group=cust % 8, amount=10.0, due_tick=due, paid=paid, notes="n" * 16)


def make_world(sups=None, invs=None, certs=None, edges=None, nodes=100, items=(), requests=(), events=(), T=500):
    w = World("TEST", "unit", 0, T)
    w.flags = {"sizes": {}, "rates": {}, "cell": {}, "nondeterministic_order": 0.0, "page_limit": 500}
    w.base = {"sup": {}, "inv": {}, "cert": {}, "edge": set()}
    for sid, rec in (sups or {}).items():
        r = dict(rec, _v=1)
        w.sup[sid] = Timeline(0, r)
        w.cat_rows.setdefault(r["category"], set()).add(sid)
        w.base["sup"][sid] = dict(r)
    for iid, rec in (invs or {}).items():
        r = dict(rec, _v=1)
        w.inv[iid] = Timeline(0, r)
        w.cust_rows.setdefault(r["customer"], set()).add(iid)
        w.base["inv"][iid] = dict(r)
    for sid in w.sup:
        c = (certs or {}).get(sid, (False, 0))
        w.cert[sid] = Timeline(0, c)
        w.base["cert"][sid] = c
    for n in range(nodes):
        w.node_comm[n] = n // max(1, nodes // 10)
    for s, d in (edges or ()):
        w.edge[(s, d)] = Timeline(0, True)
        w.out_cand.setdefault(s, set()).add(d)
        w.base["edge"].add((s, d))
    g = cohort_grants(MANIFEST)
    w.cohorts, w.principals = g, sorted(g)
    for part in all_partitions():
        w.acl[part] = Timeline(0, frozenset(p for p, gr in g.items() if part in gr))
    for it in items:
        w.items.append(it)
        if it.latent.get("L2"):
            w.ctx[it.item_id] = Timeline(0, True)
    for t, kind, p in sorted(events, key=lambda e: e[0]):
        w.apply(t, kind, p)
    for i, (t, item_id, principal) in enumerate(requests):
        w.requests.append(Request(i, t, item_id, principal, {}))
    return w


def run(w, pid, cfg=None):
    cfg = cfg if cfg is not None else next(c for p, _, c in M.policy_configs(MANIFEST) if p == pid)
    eng = Engine(MANIFEST, w, pid, cfg)
    recs = eng.run()
    for r in recs:
        r["config_index"] = 0
    orc = R.run_oracles(w, R.build_queries(recs))
    return R.classify(recs, orc)


def tl(m, d):
    """Temporary test ledger in directory d (bootstrapped once; the real ledger is never touched)."""
    from e001a import budget as B
    p = os.path.join(d, "ledger.json")
    if not os.path.exists(p):
        B.Ledger.bootstrap(p, m)
    return p
