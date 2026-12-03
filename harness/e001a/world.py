"""World model: a fully materialized, time-indexed history plus an append-only
event log (protocol §3). Policies and both oracle evaluators only *read* it.

State at tick t includes every event with tick <= t.
"""
import bisect
import json
import math
from dataclasses import dataclass, field

from .rng import Rng
from .seeds import stream_seed, canonical_parent

SUP_FCOLS = ("category", "eligible", "price")   # union of supplier template f-columns (excl. id)
INV_FCOLS = ("customer", "paid", "due_tick")
INF = math.inf
L2_FLIP = 0.02          # protocol §5.2: fact changes at rate 0.02 per item-interval


class Timeline:
    """Append-only (tick, value) series; value at t = last entry with tick <= t."""
    __slots__ = ("ticks", "vals")

    def __init__(self, t0=0, v0=None):
        self.ticks = [t0]
        self.vals = [v0]

    def set(self, t, v):
        if t == self.ticks[-1]:
            self.vals[-1] = v
        else:
            assert t > self.ticks[-1], "timeline must be appended in tick order"
            self.ticks.append(t)
            self.vals.append(v)

    def at(self, t):
        i = bisect.bisect_right(self.ticks, t) - 1
        return self.vals[i] if i >= 0 else None

    def last(self):
        return self.vals[-1]


@dataclass
class Item:
    item_id: int
    template: str
    params: dict
    latent: dict = field(default_factory=dict)   # L1/L2/L3 injections (P11)


@dataclass
class Request:
    idx: int
    tick: int
    item_id: int
    principal: str
    gaps: dict = field(default_factory=dict)      # D1/D2/D4 flags


class EventLimitExceeded(RuntimeError):
    """Raised by World.apply when an explicitly set event limit would be exceeded."""


class World:
    # Abort-only workload guard (Order 003-R8): None (default; calibration and every stage)
    # means no limit and NO behaviour change. When set (only by e001a.diagnostic.event_limit),
    # applying an event that would make the log longer than the limit raises before the
    # event is applied; no event is ever altered, skipped or reordered.
    EVENT_LIMIT = None

    def __init__(self, cell_id, split, index, ticks):
        self.cell_id, self.split, self.index, self.T = cell_id, split, index, ticks
        self.sup = {}      # id -> Timeline(rec dict | None), rec has '_v' row version
        self.inv = {}
        self.cert = {}     # sid -> Timeline((valid, expiry))
        self.edge = {}     # (s,d) -> Timeline(bool)
        self.out_cand = {}  # node -> set of dst ever seen
        self.rvc = {}      # key -> Timeline(int); key ('sup', cat, region) | ('inv', customer)
        self.gver = Timeline(0, 0)
        self.acl = {}      # partition -> Timeline(frozenset)
        self.ctx = {}      # item_id -> Timeline(bool)   (L2 side-channel fact)
        self.cat_rows = {}  # category -> set(ids) ever existing
        self.cust_rows = {}  # customer -> set(ids) ever existing
        self.node_comm = {}
        self.base = None   # snapshot used by oracle A
        self.log = []      # [(tick, kind, payload)]
        self.items = []
        self.requests = []
        self.cohorts = {}  # principal -> base grants (frozenset of partition labels)
        self.principals = []
        self.flags = {}
        self.writes = {"sup": [], "inv": [], "api": [], "graph": []}
        self._count_cache = {}
        self._memo = {}           # pure per-(key, tick) query results; valid once generation is done

    def table_writes(self, table, t0, t1):
        """True iff any write to `table` with t0 < tick <= t1."""
        ts = self.writes[table]
        i = bisect.bisect_right(ts, t0)
        return i < len(ts) and ts[i] <= t1

    def __getstate__(self):
        """Pickled for the oracle processes WITHOUT any memoized query results: each oracle
        evaluator recomputes everything from the history itself (no answer sharing)."""
        d = dict(self.__dict__)
        d["_memo"], d["_count_cache"] = {}, {}
        return d

    def __setstate__(self, d):
        self.__dict__.update(d)

    def table_write_count(self, table, t0, t1):
        """Number of writes to `table` with t0 < tick <= t1."""
        ts = self.writes[table]
        return bisect.bisect_right(ts, t1) - bisect.bisect_right(ts, t0)

    def _partition_counts(self):
        """Per-partition row-count step functions built once by replaying base + log in
        order: inv group = customer % 8 (customer moves change it), supplier region
        (immutable). Exact counts at any tick by bisection."""
        if "steps" in self._count_cache:
            return self._count_cache["steps"]
        inv_g = {iid: r["customer"] % 8 for iid, r in self.base["inv"].items()}
        sup_r = {sid: r["region"] for sid, r in self.base["sup"].items()}
        cnt = {("inv", g): 0 for g in range(8)}
        cnt.update({("sup", r): 0 for r in range(5)})
        for g in inv_g.values():
            cnt[("inv", g)] += 1
        for r in sup_r.values():
            cnt[("sup", r)] += 1
        steps = {k: ([0], [v]) for k, v in cnt.items()}

        def put(k, t):
            ts, vs = steps[k]
            if ts[-1] == t:
                vs[-1] = cnt[k]
            else:
                ts.append(t)
                vs.append(cnt[k])
        for t, kind, p in self.log:
            if kind == "inv_ins":
                g = p[1]["customer"] % 8
                inv_g[p[0]] = g
                cnt[("inv", g)] += 1
                put(("inv", g), t)
            elif kind == "inv_del":
                g = inv_g.pop(p)
                cnt[("inv", g)] -= 1
                put(("inv", g), t)
            elif kind == "inv_upd" and p[1] == "customer":
                g0, g1 = inv_g[p[0]], p[2] % 8
                if g0 != g1:
                    inv_g[p[0]] = g1
                    cnt[("inv", g0)] -= 1
                    cnt[("inv", g1)] += 1
                    put(("inv", g0), t)
                    put(("inv", g1), t)
            elif kind == "sup_ins":
                r = p[1]["region"]
                sup_r[p[0]] = r
                cnt[("sup", r)] += 1
                put(("sup", r), t)
            elif kind == "sup_del":
                r = sup_r.pop(p)
                cnt[("sup", r)] -= 1
                put(("sup", r), t)
        self._count_cache["steps"] = steps
        return steps

    def _count_at(self, key, t):
        ts, vs = self._partition_counts()[key]
        return vs[bisect.bisect_right(ts, t) - 1]

    def count_inv_in_groups(self, groups, t):
        """Number of invoice rows present at t whose partition (customer group) is in `groups`."""
        return sum(self._count_at(("inv", g), t) for g in sorted(groups))

    def count_sup_in_regions(self, regions, t):
        """Number of supplier rows present at t whose partition (region) is in `regions`."""
        return sum(self._count_at(("sup", r), t) for r in sorted(regions))

    # ---------------- accessors (history index) ----------------
    def sup_at(self, sid, t):
        tl = self.sup.get(sid)
        return tl.at(t) if tl else None

    def inv_at(self, iid, t):
        tl = self.inv.get(iid)
        return tl.at(t) if tl else None

    def cert_at(self, sid, t):
        tl = self.cert.get(sid)
        return tl.at(t) if tl else (False, 0)

    def cert_valid(self, sid, t):
        v, e = self.cert_at(sid, t)
        return bool(v) and t < e

    def edge_at(self, s, d, t):
        tl = self.edge.get((s, d))
        return bool(tl.at(t)) if tl else False

    def out_edges(self, s, t):
        key = ("out", s, t)
        v = self._memo.get(key)
        if v is None:
            v = sorted(d for d in self.out_cand.get(s, ()) if self.edge_at(s, d, t))
            self._memo[key] = v
        return list(v)

    def rvc_at(self, key, t):
        tl = self.rvc.get(key)
        return tl.at(t) if tl else 0

    def cat_rvc(self, cat, t, regions=None):
        regs = range(5) if regions is None else regions
        return sum(self.rvc_at(("sup", cat, r), t) for r in regs)

    def acl_at(self, part, t):
        tl = self.acl.get(part)
        return tl.at(t) if tl else frozenset()

    def acl_version(self, part, t):
        tl = self.acl.get(part)
        if not tl:
            return 0
        return bisect.bisect_right(tl.ticks, t)

    def ctx_at(self, item_id, t):
        tl = self.ctx.get(item_id)
        return tl.at(t) if tl else None

    def sup_rows_in_cat(self, cat, t, regions=None):
        """Rows of category `cat` at tick t (id order), optionally restricted to regions.
        Memoized per (cat, t): the world is immutable once generated (exact same result)."""
        key = ("cat", cat, t)
        rows = self._memo.get(key)
        if rows is None:
            rows = []
            for sid in sorted(self.cat_rows.get(cat, ())):
                r = self.sup_at(sid, t)
                if r is not None and r["category"] == cat:
                    rows.append((sid, r))
            self._memo[key] = rows
        if regions is None:
            return list(rows)
        return [(sid, r) for sid, r in rows if r["region"] in regions]

    def bfs4_at(self, x, t):
        """Pure 4-hop BFS from x at tick t: (reach, parent, adjacency reads in execution
        order). Memoized per (x, t); callers receive copies."""
        key = ("bfs4", x, t)
        v = self._memo.get(key)
        if v is None:
            reach, parent, frontier, adj = {x}, {}, [x], []
            for _ in range(4):
                nxt = []
                for n in frontier:
                    outs = self.out_edges(n, t)
                    adj.append((n, list(outs)))
                    for d in outs:
                        if d not in reach:
                            reach.add(d)
                            parent[d] = n
                            nxt.append(d)
                frontier = nxt
            v = (frozenset(reach), dict(parent), tuple((n, tuple(o)) for n, o in adj))
            self._memo[key] = v
        reach, parent, adj = v
        return set(reach), dict(parent), [(n, list(o)) for n, o in adj]

    def inv_rows_of(self, cust, t):
        out = []
        for iid in sorted(self.cust_rows.get(cust, ())):
            r = self.inv_at(iid, t)
            if r is not None and r["customer"] == cust:
                out.append((iid, r))
        return out

    # ---------------- mutation (generator only) ----------------
    def _bump(self, key, t):
        tl = self.rvc.setdefault(key, Timeline(0, 0))
        tl.set(t, tl.last() + 1)

    def apply(self, t, kind, p):
        """Apply one primitive event at tick t and append it to the log."""
        lim = World.EVENT_LIMIT
        if lim is not None and len(self.log) >= lim:
            raise EventLimitExceeded(f"event limit {lim} reached before event {len(self.log) + 1}")
        self.log.append((t, kind, p))
        tbl = {"sup_upd": "sup", "sup_ins": "sup", "sup_del": "sup", "inv_upd": "inv", "inv_ins": "inv",
               "inv_del": "inv", "cert": "api", "edge": "graph"}.get(kind)
        if tbl:
            self.writes[tbl].append(t)
        if kind == "sup_upd":
            sid, fld, val = p
            cur = dict(self.sup[sid].last())
            cur[fld] = val
            cur["_v"] += 1
            prev = self.sup[sid].last()
            self.sup[sid].set(t, cur)
            if fld in SUP_FCOLS:
                self._bump(("sup", cur["category"], cur["region"]), t)
            if fld == "category" and prev["category"] != val:      # key move (§3.5 item 4): old range too
                self._bump(("sup", prev["category"], prev["region"]), t)
                self.cat_rows.setdefault(val, set()).add(sid)
        elif kind == "sup_ins":
            sid, rec = p
            rec = dict(rec, _v=1)
            self.sup.setdefault(sid, Timeline(0, None)).set(t, rec)
            self.cat_rows.setdefault(rec["category"], set()).add(sid)
            self._bump(("sup", rec["category"], rec["region"]), t)
        elif kind == "sup_del":
            sid = p
            cur = self.sup[sid].last()
            self.sup[sid].set(t, None)
            self._bump(("sup", cur["category"], cur["region"]), t)
        elif kind == "inv_upd":
            iid, fld, val = p
            cur = dict(self.inv[iid].last())
            cur[fld] = val
            cur["_v"] += 1
            prev = self.inv[iid].last()
            self.inv[iid].set(t, cur)
            if fld in INV_FCOLS:
                self._bump(("inv", cur["customer"]), t)
            if fld == "customer" and prev["customer"] != val:      # key move (§3.5 item 4): old range too
                self._bump(("inv", prev["customer"]), t)
                self.cust_rows.setdefault(val, set()).add(iid)
        elif kind == "inv_ins":
            iid, rec = p
            rec = dict(rec, _v=1)
            self.inv.setdefault(iid, Timeline(0, None)).set(t, rec)
            self.cust_rows.setdefault(rec["customer"], set()).add(iid)
            self._bump(("inv", rec["customer"]), t)
        elif kind == "inv_del":
            iid = p
            cur = self.inv[iid].last()
            self.inv[iid].set(t, None)
            self._bump(("inv", cur["customer"]), t)
        elif kind == "cert":
            sid, valid, exp = p
            self.cert.setdefault(sid, Timeline(0, (False, 0))).set(t, (bool(valid), exp))
        elif kind == "edge":
            s, d, exists = p
            self.edge.setdefault((s, d), Timeline(0, False)).set(t, bool(exists))
            self.out_cand.setdefault(s, set()).add(d)
            self.gver.set(t, self.gver.last() + 1)
        elif kind == "acl":
            part, principal, grant = p
            tl = self.acl[part]
            cur = set(tl.last())
            (cur.add if grant else cur.discard)(principal)
            tl.set(t, frozenset(cur))
        elif kind == "ctx":
            item_id, val = p
            self.ctx[item_id].set(t, bool(val))
        else:
            raise ValueError(f"unknown event kind {kind}")


# ---------------- partitions & cohorts ----------------
def sup_part(region):
    return f"sup:{region}"


def inv_part(group):
    return f"inv:{group}"


def com_part(c):
    return f"com:{c}"


API_PART = "api"


def cohort_grants(m):
    """principal -> frozenset(partition labels) from manifest acl.cohorts."""
    out = {}
    for _, c in m["acl"]["cohorts"].items():
        parts = set()
        regs = range(5) if c["suppliers_regions"] == "all" else c["suppliers_regions"]
        grps = range(8) if c["invoice_groups"] == "all" else c["invoice_groups"]
        coms = range(10) if c["communities"] == "all" else c["communities"]
        parts |= {sup_part(r) for r in regs}
        parts |= {inv_part(g) for g in grps}
        parts |= {com_part(x) for x in coms}
        if c["S_api"]:
            parts.add(API_PART)
        for p in c["principals"]:
            out[p] = frozenset(parts)
    return out


def all_partitions():
    return ([sup_part(r) for r in range(5)] + [inv_part(g) for g in range(8)]
            + [com_part(c) for c in range(10)] + [API_PART])


# ---------------- generator ----------------
DEFAULT_SIZES = dict(ticks=2000, suppliers=2000, categories=20, regions=5, invoices=5000, customers=400,
                     nodes=1000, communities=10, edges=4000, items=200, requests=1000)


def _base(world, m, rng, sz):
    g = m["generator"]
    world.base = {"sup": {}, "inv": {}, "cert": {}, "edge": set()}
    for sid in range(sz["suppliers"]):
        rec = dict(category=rng.randint(0, sz["categories"] - 1), region=rng.randint(0, sz["regions"] - 1),
                   price=round(rng.lognormal(g["suppliers"]["price"]["mu"], g["suppliers"]["price"]["sigma"]), 2),
                   eligible=rng.bernoulli(g["suppliers"]["eligible"]["p"]), rating=rng.randint(1, 5),
                   notes=rng.random_string(16), _v=1)
        world.sup[sid] = Timeline(0, rec)
        world.cat_rows.setdefault(rec["category"], set()).add(sid)
        world.base["sup"][sid] = dict(rec)
        valid = rng.bernoulli(g["api_certification"]["valid"]["p"])
        exp = rng.randint(0, sz["ticks"] + 500)
        world.cert[sid] = Timeline(0, (valid, exp))
        world.base["cert"][sid] = (valid, exp)
    for iid in range(sz["invoices"]):
        cust = rng.randint(0, sz["customers"] - 1)
        rec = dict(customer=cust, group=cust % 8, amount=round(rng.lognormal(6.0, 1.0), 2),
                   due_tick=rng.randint(0, sz["ticks"] + 500), paid=rng.bernoulli(g["invoices"]["paid"]["p"]),
                   notes=rng.random_string(16), _v=1)
        world.inv[iid] = Timeline(0, rec)
        world.cust_rows.setdefault(cust, set()).add(iid)
        world.base["inv"][iid] = dict(rec)
    per = sz["nodes"] // sz["communities"]
    for n in range(sz["nodes"]):
        world.node_comm[n] = n // per
    seen = set()
    while len(seen) < sz["edges"]:
        s = rng.randint(0, sz["nodes"] - 1)
        if rng.bernoulli(g["graph"]["intra_community_share"]):
            c = world.node_comm[s]
            d = rng.randint(c * per, c * per + per - 1)
        else:
            d = rng.randint(0, sz["nodes"] - 1)
        if s == d or (s, d) in seen:
            continue
        seen.add((s, d))
        world.edge[(s, d)] = Timeline(0, True)
        world.out_cand.setdefault(s, set()).add(d)
    world.base["edge"] = set(seen)
    world.base["sizes"] = dict(sz)


def _invariant_key(cell_id, split, index, salt_str, sz, cell):
    c = {k: v for k, v in cell.items() if k not in ("q_auth", "purpose")}
    return (cell_id, split, index, salt_str, json.dumps(sz, sort_keys=True), json.dumps(c, sort_keys=True, default=str))


def _snapshot(w, slots, races):
    """Rate-invariant products of generation: base tables, items + latent injections,
    request slots, race schedule. Deep copies; never shared mutably with any world."""
    import copy
    return {"base": copy.deepcopy(w.base), "node_comm": dict(w.node_comm),
            "items": [(it.item_id, it.template, copy.deepcopy(it.params), copy.deepcopy(it.latent)) for it in w.items],
            "slots": list(slots), "races": copy.deepcopy(races), "races_flag": copy.deepcopy(w.flags.get("races"))}


def _restore(w, snap):
    """Rebuild the post-invariant state exactly as _base + items + latent produced it."""
    import copy
    b = copy.deepcopy(snap["base"])
    w.base = b
    for sid, rec in b["sup"].items():
        w.sup[sid] = Timeline(0, dict(rec))
        w.cat_rows.setdefault(rec["category"], set()).add(sid)
        w.cert[sid] = Timeline(0, b["cert"][sid])
    for iid, rec in b["inv"].items():
        w.inv[iid] = Timeline(0, dict(rec))
        w.cust_rows.setdefault(rec["customer"], set()).add(iid)
    w.node_comm = dict(snap["node_comm"])
    for (s_, d) in sorted(b["edge"]):
        w.edge[(s_, d)] = Timeline(0, True)
        w.out_cand.setdefault(s_, set()).add(d)
    for iid, tid, params, latent in snap["items"]:
        it = Item(iid, tid, copy.deepcopy(params), copy.deepcopy(latent))
        w.items.append(it)
        if latent.get("L2"):
            w.ctx[iid] = Timeline(0, True)
    w.flags["races"] = copy.deepcopy(snap["races_flag"])
    return list(snap["slots"]), copy.deepcopy(snap["races"])


def generate(m, cell_id, split, index, salt_str, rates=None, sizes=None, overrides=None, base_cache=None):
    """Build a World. `rates` = {'r_mat','r_f','r_nonf'} per tick; required until
    manifest calibrated_rates is filled (Stage B).

    base_cache (Order 003-R2, exact reuse): a dict shared across calls that differ only in
    rates/q_auth. The rate-invariant products (base tables, items, latent injections,
    request slots, race schedule) are generated once with their own RNG streams and
    restored from deep copies afterwards; event generation, principal sampling and L2 flips
    are always recomputed. The resulting world is identical (tests: state digest)."""
    sz = dict(DEFAULT_SIZES, **(sizes or {}))
    cell = dict(m["cells"][cell_id], **(overrides or {}))
    if rates is None:
        cr = m.get("calibrated_rates")
        if not isinstance(cr, dict) or canonical_parent(cell_id) not in cr:
            raise RuntimeError("event rates not calibrated (Stage B pending); pass explicit rates")
        rates = cr[canonical_parent(cell_id)]
    w = World(cell_id, split, index, sz["ticks"])
    w.flags = {"sizes": sz, "rates": dict(rates), "cell": {k: v for k, v in cell.items() if k != "purpose"},
               "nondeterministic_order": m["world"]["nondeterministic_order"],
               "page_limit": m["sources"]["S_rel"]["page_limit_rows"]}
    grants = cohort_grants(m)
    key = _invariant_key(cell_id, split, index, salt_str, sz, cell) if base_cache is not None else None
    hit = key is not None and key in base_cache
    if hit:
        slots, races = _restore(w, base_cache[key])
    else:
        _base(w, m, Rng(stream_seed("base", cell_id, split, index, salt_str)), sz)
    w.cohorts = grants
    w.principals = sorted(grants)
    for part in all_partitions():
        w.acl[part] = Timeline(0, frozenset(p for p, g in grants.items() if part in g))
    if not hit:
        slots, races = _generate_invariant(w, m, cell_id, split, index, salt_str, sz, cell)
        if key is not None:
            base_cache[key] = _snapshot(w, slots, races)
    return _generate_rest(w, m, cell_id, split, index, salt_str, sz, cell, rates, slots, races)


def _generate_invariant(w, m, cell_id, split, index, salt_str, sz, cell):
    """Items, latent injections, request slots and race schedule (rate-invariant)."""
    # items
    from .templates import TEMPLATE_IDS
    ir = Rng(stream_seed("items", cell_id, split, index, salt_str))
    tmpl_list = list(m["templates"].keys()) if cell["templates"] == "all" else list(cell["templates"])
    for k in range(sz["items"]):
        tid = tmpl_list[k % len(tmpl_list)] if len(tmpl_list) > 1 else tmpl_list[0]
        assert tid in TEMPLATE_IDS, tid
        cat = ir.randint(0, sz["categories"] - 1)
        params = {}
        if tid == "T1_EXIST_POINT":
            rows = sorted(w.cat_rows.get(cat, ())) or [0]
            params = {"k": cat, "w": ir.choice(rows)}
        elif tid == "T6_ABSENT_OVERDUE":
            params = {"u": ir.randint(0, sz["customers"] - 1)}
        elif tid == "T8_PATH4":
            params = {"x": ir.randint(0, sz["nodes"] - 1), "y": ir.randint(0, sz["nodes"] - 1)}
        else:
            params = {"k": cat}
        w.items.append(Item(k, tid, params))

    # latent gaps (gaps stream; own cell id)
    gr = Rng(stream_seed("gaps", cell_id, split, index, salt_str))
    lat = cell.get("latent_gaps", m["primary_defaults"]["latent_gaps"])
    for it in w.items:
        if gr.bernoulli(lat.get("L1", 0.0)) and it.template in ("T1_EXIST_POINT", "T2_EXIST_ANY"):
            # §5.2: the extra row comes from a partition the requester can read. Interpretation
            # (review 6116095070): it is drawn from the item's authorized domain at generation,
            # i.e. a base supplier whose partition is already in the item's R(K) at tick 0. Both
            # oracles add the extra row's actual partition to R(K); the policy receipt omits it.
            regs = ({w.base["sup"][it.params["w"]]["region"]} if it.template == "T1_EXIST_POINT"
                    else {r["region"] for _, r in w.sup_rows_in_cat(it.params["k"], 0)})
            cands = sorted(sid for sid, r in w.base["sup"].items() if r["region"] in regs)
            if cands:
                it.latent["L1_extra_row"] = gr.choice(cands)
        if gr.bernoulli(lat.get("L2", 0.0)):
            it.latent["L2"] = True
            w.ctx[it.item_id] = Timeline(0, True)
        if gr.bernoulli(lat.get("L3", 0.0)) and "k" in it.params and it.template != "T1_EXIST_POINT":
            it.latent["L3_omit_region"] = gr.randint(0, sz["regions"] - 1)

    # request slots (ticks, items) first, so that race windows are known to the event generator
    from .requests import draw_request_slots, make_requests
    from .events import run_events, race_schedule
    req_seed = stream_seed("requests", cell_id, split, index, salt_str)
    slots = draw_request_slots(w, Rng(req_seed), sz)
    ev_seed = stream_seed("events", cell_id, split, index, salt_str)
    races = race_schedule(w, m, cell, slots, Rng(ev_seed ^ 0x52414345), sz)
    return slots, races


def _generate_rest(w, m, cell_id, split, index, salt_str, sz, cell, rates, slots, races):
    """Rate-dependent part: events, principal sampling, L2 flips."""
    from .requests import make_requests
    from .events import run_events
    req_seed = stream_seed("requests", cell_id, split, index, salt_str)
    ev_seed = stream_seed("events", cell_id, split, index, salt_str)
    # events (with races injected inside request validation windows)
    run_events(w, m, cell, rates, Rng(ev_seed), sz, races=races)

    # requests: principal sampling against the generated ACL history
    make_requests(w, m, cell, slots, Rng(req_seed ^ 0x5052494E),
                  Rng(stream_seed("gaps", cell_id, split, index, salt_str) ^ 0x5DEECE66D), sz)

    # L2 (§5.2): the request-context fact changes with probability L2_FLIP per item-interval
    # (consecutive requests on the item), at a uniform tick inside the interval. Exact per
    # interval, so it is generated after the requests, on the gaps stream (own cell id).
    l2 = Rng(stream_seed("gaps", cell_id, split, index, salt_str) ^ 0x4C32)
    by_item = {}
    for r in w.requests:
        by_item.setdefault(r.item_id, []).append(r.tick)
    flips = []
    for it in w.items:
        if not it.latent.get("L2"):
            continue
        ticks = by_item.get(it.item_id, [])
        for a, b in zip(ticks, ticks[1:]):
            if b > a and l2.bernoulli(L2_FLIP):
                flips.append((l2.randint(a + 1, b), it.item_id))
    for t, iid in sorted(flips):
        w.apply(t, "ctx", (iid, not w.ctx[iid].last()))
    w.log.sort(key=lambda e: e[0])     # stable: keeps same-tick order of earlier events
    w._memo.clear()                    # memos are only valid for the finished history
    w._count_cache.clear()
    return w


def world_state_digest(w) -> str:
    """Digest of the COMPLETE generated state (all timelines, counters, ACLs, contexts,
    base tables, items, requests, flags); used to prove exact equivalence of optimized
    generation paths."""
    import hashlib
    h = hashlib.sha256()

    def put(x):
        h.update(json.dumps(x, sort_keys=True, default=lambda o: sorted(o) if isinstance(o, (set, frozenset)) else str(o)).encode())
    for name in ("sup", "inv", "cert", "edge", "rvc", "acl", "ctx"):
        d = getattr(w, name)
        for k in sorted(d, key=repr):
            put([name, repr(k), d[k].ticks, d[k].vals])
    put(["gver", w.gver.ticks, w.gver.vals])
    put(["base", {k: v for k, v in w.base.items() if k != "edge"}, sorted(w.base["edge"])])
    put(["cat_rows", {k: sorted(v) for k, v in w.cat_rows.items()}])
    put(["cust_rows", {k: sorted(v) for k, v in w.cust_rows.items()}])
    put(["out_cand", {k: sorted(v) for k, v in w.out_cand.items()}])
    put(["node_comm", w.node_comm, "writes", w.writes])
    put(["items", [(it.item_id, it.template, it.params, it.latent) for it in w.items]])
    put(["requests", [(r.idx, r.tick, r.item_id, r.principal, sorted(r.gaps.items())) for r in w.requests]])
    put(["log", w.log, "flags", w.flags, "principals", w.principals])
    return h.hexdigest()


def world_fingerprint(w) -> str:
    """Stable hash of the event log + requests (for byte-identical replay checks)."""
    import hashlib
    h = hashlib.sha256()
    for e in w.log:
        h.update(json.dumps(e, sort_keys=True, default=list).encode())
    for r in w.requests:
        h.update(json.dumps([r.idx, r.tick, r.item_id, r.principal, sorted(r.gaps.items())]).encode())
    return h.hexdigest()
