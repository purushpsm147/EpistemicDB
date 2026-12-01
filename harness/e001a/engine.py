"""Policy execution engine (protocol §4.2-§4.3a, §5, §7, §8 + addendum 2/3).

The engine never imports oracle modules (process isolation is additionally
enforced in cli/oracle_proc). Policies see only what a Reader returns.
"""
import hashlib
import json
import math
from dataclasses import dataclass, field

from . import templates as T
from .world import sup_part, inv_part, com_part, API_PART

INF = math.inf


def _canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=list)


def _vhash(v):
    return hashlib.sha256(_canon(v).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- ledger
class Ledger:
    """CU components (§8.1). Latency (§8.4) is tracked separately in `lat_ms` and is
    never part of `total`."""
    KEYS = ("qcu_read", "qcu_fence", "qcu_acl", "tok_uncached", "tok_cached", "tok_write", "tok_out",
            "cu_receipt", "cu_storage", "cu_monitor")

    def __init__(self):
        self.c = {k: 0.0 for k in self.KEYS}
        self.lat_ms = 0.0
        self.prefix_calls = []

    def add(self, k, v):
        self.c[k] += v

    def total(self, cost):
        lam = cost["lambda_qcu"]
        return ((self.c["qcu_read"] + self.c["qcu_fence"] + self.c["qcu_acl"]) * lam
                + self.c["tok_uncached"] * cost["price_uncached_input"]
                + self.c["tok_cached"] * cost["price_uncached_input"] * cost["cache_read_multiplier"]
                + self.c["tok_write"] * cost["price_uncached_input"] * cost["cache_write_multiplier"]
                + self.c["tok_out"] * cost["price_uncached_input"] * cost["output_multiplier"]
                + self.c["cu_receipt"] + self.c["cu_storage"] + self.c["cu_monitor"])


SUP, INV, GRAPH, API_SRC = "S_rel.suppliers", "S_rel.invoices", "S_graph", "S_api"


# ---------------------------------------------------------------- reader
class Reader:
    """One request attempt's view: a snapshot at t_snap plus the non-snapshot API.

    Every charged read goes through `_q`, which records its source table (smoke check 6),
    its latency (§8.4) and its query key. A key charged twice within one attempt is
    counted in `double_charges` (smoke check 8): snapshot reads are cached per attempt, so
    replay-result reuse never pays twice. An API call is a non-snapshot read whose result
    holds only at its completion tick, so its key includes that tick."""
    API = API_PART

    def __init__(self, world, t0, ledger, acc, item, request, attempt, read_ticks, lat=None):
        self.w, self.t_snap, self.clock, self.led, self.acc = world, t0, t0, ledger, acc
        self.item, self.req, self.attempt, self.rt = item, request, attempt, read_ticks
        self.lat = lat or {}
        self.deps = {}
        self.cache = {}
        self.charged = set()
        self.double_charges = 0
        self.sources = set()
        self._nops = 0

    # -- helpers
    def _q(self, key, qcu, source, lat_ms):
        if key in self.charged:
            self.double_charges += 1
        self.charged.add(key)
        self.led.add("qcu_read", qcu)
        self.led.lat_ms += lat_ms
        if source:
            self.sources.add(source)

    def _l(self, k, n=1.0):
        return self.lat.get(k, 0.0) * n

    def declared_regions(self, item):
        om = item.latent.get("L3_omit_region")
        return None if om is None else tuple(r for r in range(5) if r != om)

    def part_of_sup(self, sid, rec=None):
        """Partition of supplier `sid`: region is immutable, so it comes from the record
        read at this snapshot or, if the row is absent at the snapshot, from the immutable
        base identity. Never from a later (future) timeline value."""
        if rec is None:
            rec = self.w.sup_at(sid, self.t_snap)
        if rec is None:
            rec = self.w.base["sup"].get(sid)
        if rec is None:
            raise KeyError(f"supplier {sid} has no snapshot record and no base identity")
        return sup_part(rec["region"])

    def part_of_cust(self, u):
        return inv_part(u % 8)

    def part_of_node(self, n):
        return com_part(self.w.node_comm[n])

    def _nondet(self, n):
        self._nops += 1
        h = hashlib.sha256(f"{self.req.idx}|{self.attempt}|{self._nops}".encode()).digest()
        return (h[0] / 256.0) < self.w.flags.get("nondeterministic_order", 0.3) and n > 1, h

    # -- relational reads (snapshot at t_snap)
    def point_sup(self, sid, O=None, unlogged=False):
        key = ("point_sup", sid)
        if key in self.cache:
            rec = self.cache[key]
        else:
            self._q(key, self.acc["point"], SUP, self._l("point"))
            rec = self.w.sup_at(sid, self.t_snap)
            self.cache[key] = rec
        if not unlogged:
            self.deps[("sup_v", sid)] = rec["_v"] if rec else -1
            if O is not None:
                O.append(("point_sup", sid, rec))
        return rec

    def point_inv(self, iid):
        key = ("point_inv", iid)
        if key in self.cache:
            rec = self.cache[key]
        else:
            self._q(key, self.acc["point"], INV, self._l("point"))
            rec = self.w.inv_at(iid, self.t_snap)
            self.cache[key] = rec
        self.deps[("inv_v", iid)] = rec["_v"] if rec else -1
        return rec

    def version_sup(self, sid):
        key = ("version_sup", sid)
        if key not in self.cache:
            self._q(key, self.acc["version_read"], SUP, self._l("version_read"))
            rec = self.w.sup_at(sid, self.t_snap)
            self.cache[key] = rec["_v"] if rec else -1
        self.deps[("sup_v", sid)] = self.cache[key]
        return self.cache[key]

    def probe_cat(self, cat, limit, O=None, regions=None):
        key = ("probe_cat", cat, limit, regions)
        rows = self.cache.get(key)
        if rows is None:
            rs = self.w.sup_rows_in_cat(cat, self.t_snap, regions)
            rows = T._elig_order(rs)[:limit]
            self._q(key, self.acc["indexed_probe_base"] + self.acc["indexed_probe_per_row"] * len(rows), SUP,
                    self._l("indexed_probe"))
            self.cache[key] = rows
        self.deps[("cat", cat, regions)] = self.w.cat_rvc(cat, self.t_snap, regions)
        if O is not None:
            O.append(("probe_cat", (cat, limit, regions), [list(r) for r in rows]))
        return rows

    def scan_cat(self, cat, O=None, regions=None):
        key = ("scan_cat", cat, regions)
        rows = self.cache.get(key)
        if rows is None:
            rows = self.w.sup_rows_in_cat(cat, self.t_snap, regions)
            n = len(rows)
            q = self.acc["scan_per_row"] * n
            if self.req.gaps.get("D1") and n > self.w.flags.get("page_limit", 500):
                q += math.ceil(n / self.w.flags.get("page_limit", 500)) - 1   # paginate to completion
            self._q(key, q, SUP, self._l("scan_per_row", n))
            self.clock += self.rt["scan"]
            self.cache[key] = rows
        self.deps[("cat", cat, regions)] = self.w.cat_rvc(cat, self.t_snap, regions)
        if O is not None:
            perm, h = self._nondet(len(rows))
            phys = list(rows)
            if perm:
                phys = phys[1:] + phys[:1]
            O.append(("scan_cat", (cat, regions), [[sid, r] for sid, r in phys]))
        return rows

    def scan_inv(self, cust, O=None):
        key = ("scan_inv", cust)
        rows = self.cache.get(key)
        if rows is None:
            rows = self.w.inv_rows_of(cust, self.t_snap)
            self._q(key, self.acc["scan_per_row"] * len(rows), INV, self._l("scan_per_row", len(rows)))
            self.clock += self.rt["scan"]
            self.cache[key] = rows
        self.deps[("inv", cust)] = self.w.rvc_at(("inv", cust), self.t_snap)
        if O is not None:
            perm, h = self._nondet(len(rows))
            phys = list(rows)
            if perm:
                phys = phys[1:] + phys[:1]
            O.append(("scan_inv", cust, [[iid, r] for iid, r in phys]))
        return rows

    def probe_inv_overdue(self, cust):
        key = ("probe_inv_overdue", cust, self.clock)    # time-dependent predicate (due_tick < clock)
        rows = self.cache.get(key)
        if rows is None:
            rows = [(iid, r) for iid, r in self.w.inv_rows_of(cust, self.t_snap)
                    if not r["paid"] and r["due_tick"] < self.clock][:1]
            self._q(key, self.acc["indexed_probe_base"] + self.acc["indexed_probe_per_row"] * len(rows), INV,
                    self._l("indexed_probe"))
            self.cache[key] = rows
        self.deps[("inv", cust)] = self.w.rvc_at(("inv", cust), self.t_snap)
        return rows

    def _counter(self, key, source, fn):
        if key not in self.cache:
            self._q(key, self.acc["range_version_counter"] if key[0] != "graph_version" else self.acc["graph_version"],
                    source, self._l("version_read"))
            self.cache[key] = fn()
        return self.cache[key]

    def cat_counter(self, cat, regions=None):
        v = self._counter(("rvc_cat", cat, regions), SUP, lambda: self.w.cat_rvc(cat, self.t_snap, regions))
        self.deps[("cat", cat, regions)] = v
        return v

    def inv_counter(self, cust):
        v = self._counter(("rvc_inv", cust), INV, lambda: self.w.rvc_at(("inv", cust), self.t_snap))
        self.deps[("inv", cust)] = v
        return v

    cat_counter_value = cat_counter
    inv_counter_value = inv_counter

    def graph_version(self):
        v = self._counter(("graph_version",), GRAPH, lambda: self.w.gver.at(self.t_snap))
        self.deps[("graph",)] = v
        return v

    graph_version_value = graph_version

    def edge_exists(self, s, d):
        key = ("edge", s, d)
        if key not in self.cache:
            self._q(key, self.acc["point"], GRAPH, self._l("point"))
            self.cache[key] = self.w.edge_at(s, d, self.t_snap)
        self.deps[("graph",)] = self.w.gver.at(self.t_snap)
        return self.cache[key]

    def bfs4(self, x, O=None):
        """4-hop BFS from x. O records every executed adjacency read, in execution order:
        ("adj", node, [out-neighbours]). Exact replay (B3/B4L) compares these raw results,
        not the reachable-set summary."""
        key = ("bfs4", x)
        if key in self.cache:
            reach, parent, comms, adj = self.cache[key]
        else:
            reach, parent, frontier, adj = {x}, {}, [x], []
            for _ in range(4):
                nxt = []
                for n in frontier:
                    outs = self.w.out_edges(n, self.t_snap)
                    adj.append((n, list(outs)))
                    for d in outs:
                        if d not in reach:
                            reach.add(d)
                            parent[d] = n
                            nxt.append(d)
                frontier = nxt
            self._q(key, self.acc["graph_neighbours"] * len(adj), GRAPH, self._l("graph_neighbours", len(adj)))
            comms = {com_part(self.w.node_comm[n]) for n in reach}
            self.cache[key] = (reach, parent, comms, adj)
        self.deps[("graph",)] = self.w.gver.at(self.t_snap)
        if O is not None:
            for n, outs in adj:
                O.append(("adj", n, list(outs)))
        return reach, parent, comms

    def cat_partitions(self, cat):
        key = ("member_cat", cat)
        if key not in self.cache:
            self._q(key, 2.0, SUP, self._l("version_read"))      # §5.3 membership maintenance: 2 QCU
            self.cache[key] = frozenset(sup_part(r["region"]) for _, r in self.w.sup_rows_in_cat(cat, self.t_snap))
        self.deps[("cat", cat, None)] = self.w.cat_rvc(cat, self.t_snap)
        return self.cache[key]

    def broad_scan(self, source, qcu, rows):
        """B0's authorized related-table reads (§5.3); they do not affect f."""
        self._q(("broad", source), qcu, source, self._l("scan_per_row", rows))

    # -- API (non-snapshot, issued last, state at completion tick)
    def api(self, sid, O=None):
        self.clock += self.rt["api_point"]
        self._q(("api", sid, self.clock), self.acc["api_point"], API_SRC, self._l("api_point"))
        valid, exp = self.w.cert_at(sid, self.clock)
        valid = bool(valid) and self.clock < exp
        if O is not None:
            O.append(("api", sid, [valid, exp]))
        return valid, exp

    # -- fence (atomic V1 vs this request's V0)
    def dep_value(self, key, t):
        k = key[0]
        if k == "sup_v":
            r = self.w.sup_at(key[1], t)
            return r["_v"] if r else -1
        if k == "inv_v":
            r = self.w.inv_at(key[1], t)
            return r["_v"] if r else -1
        if k == "cat":
            return self.w.cat_rvc(key[1], t, key[2])
        if k == "inv":
            return self.w.rvc_at(("inv", key[1]), t)
        if k == "graph":
            return self.w.gver.at(t)
        raise KeyError(key)


# ---------------------------------------------------------------- entries
@dataclass
class Entry:
    """Persisted per-item state of a reuse policy. Only the state the policy's receipt
    persists is kept (others are None / empty), and every persisted scalar is charged
    (see Engine._receipt_scalars)."""
    value: object
    witness: object
    witness_rows: list
    O: list
    expiry: float
    partitions: frozenset          # declared R(K) at the snapshot: partitions(O) | partitions(D(c))
    o_partitions: frozenset        # partitions of the rows actually observed (kept until replaced)
    counters: dict
    rk_version: object             # version of the R(K) membership index (§5.3) at the snapshot
    row_versions: dict
    t_stored: int
    t_origin: int                  # snapshot tick of the derivation that produced the value
    n_fields: int
    last_storage: int
    changes: int = 0
    age_obs: int = 0
    invalidated: bool = False


def _witness_rows(d):
    ids = []
    for op, args, res in d.O:
        if op == "probe_cat":
            ids += [sid for _, sid in res]
        elif op == "scan_inv":
            ids += [iid for iid, _ in res]
        elif op == "point_sup":
            ids.append(args)
    return ids


def _scalars(x):
    if isinstance(x, (list, tuple)):
        return sum(_scalars(v) for v in x) if x else 1
    if isinstance(x, dict):
        return sum(_scalars(v) for v in x.values()) if x else 1
    return 1


SUP_F = ("category", "eligible", "price")       # supplier f-columns besides id (manifest templates)
INV_F = ("customer", "paid", "due_tick")        # invoice f-columns besides id


def _O_scalars(O, mode):
    """Scalars persisted for an O-results receipt: one per returned scalar field, repeated
    rows included, plus one per operation (its identity/arguments)."""
    n = 0
    for op, args, res in O:
        n += 1
        if op in ("scan_cat", "scan_inv"):
            per = (1 + len(SUP_F if op == "scan_cat" else INV_F)) if mode == "fcols" else None
            n += sum(per if per else 1 + len(rec) for _, rec in res)
        elif op == "point_sup":
            n += 1 if res is None else (1 + len(SUP_F) if mode == "fcols" else 1 + len(res))
        elif op == "probe_cat":
            n += 2 * len(res)
        elif op == "api":
            n += 2
        elif op == "adj":
            n += 1 + len(res)
    return n


def _repr_O(O, mode):
    """raw: results exactly as executed (B3). canon: lossless canonical form, i.e. scan rows
    and adjacency reads ordered by key (B4L). fcols: canonical form projected onto the
    templates' f-columns (C1i): suppliers (id, category, eligible, price), invoices (id,
    customer, paid, due_tick); probe, API and adjacency results are already f-column-only."""
    out = []
    for op, args, res in O:
        if mode == "raw":
            out.append([op, args, res])
            continue
        r = res
        if op in ("scan_cat", "scan_inv"):
            r = sorted(res, key=lambda x: x[0])
            if mode == "fcols":
                keep = SUP_F if op == "scan_cat" else INV_F
                r = [[i, {k: rec[k] for k in keep}] for i, rec in r]
        elif op == "point_sup" and mode == "fcols" and res:
            r = {k: res[k] for k in SUP_F}
        out.append([op, args, r])
    if mode != "raw":
        out.sort(key=lambda e: _canon(e[:2]))    # canonical: order-independent over operations
    return _canon(out)


# ---------------------------------------------------------------- engine
class Engine:
    def __init__(self, m, world, policy, cfg):
        self.m, self.w, self.pid, self.cfg = m, world, policy, cfg
        self.cost = dict(m["cost"])
        if "cache_read_multiplier" in world.flags.get("cell", {}):
            self.cost["cache_read_multiplier"] = world.flags["cell"]["cache_read_multiplier"]
        self.acc = m["access_cost_qcu"]
        self.rt = m["read_ticks"]
        self.tok = m["tokens"]
        self.hist = {}       # item_id -> [(t_stored, Entry | None)] sorted by t_stored (None = dropped receipt)
        self.cohort_of = {}
        for cname, c in m["acl"]["cohorts"].items():
            for p in c["principals"]:
                self.cohort_of[p] = cname
        rf = m["receipt_fields"].get(policy, [])
        self.rf = rf if isinstance(rf, list) else [rf]
        self.items = {it.item_id: it for it in world.items}
        self.lat = m["latency_ms"]
        self.extra_cu = 0.0

    # -- inference with identical cache model for all policies
    def _infer(self, led, item, principal, t, evidence_rows):
        """Token charges for one inference call. The uncached evidence/question tokens and
        output are charged now. The cacheable prefix is settled CHRONOLOGICALLY after the run
        (`_settle_prefix`): requests are processed in arrival order, but a long derivation can
        complete after a later request's inference, so the cache state at a call is
        determined by the calls that precede it in time, not in processing order."""
        key = (item.template, self.cohort_of[principal])
        unc = min(evidence_rows, self.tok["evidence_row_cap"]) * self.tok["evidence_per_row"] + self.tok["question"]
        led.add("tok_uncached", unc)
        led.add("tok_out", self.tok["output"])
        led.lat_ms += unc * self.lat["prefill_per_uncached_token"] + self.tok["output"] * self.lat["decode_per_output_token"]
        led.prefix_calls.append((t, key))

    def _settle_prefix(self, out, ledgers):
        """Identical cache model for all policies (§8.3): one entry per (template, cohort),
        resident while the gap since the immediately preceding call is <= TTL; each call
        refreshes residency. Calls are ordered by (tick, request index, call order within the
        request); a call never sees a call that is later in that order, so no negative-age
        hit is possible. A hit charges the cached prefix; a miss/expiry charges the write
        premium, which replaces the uncached price."""
        calls = []
        for ri, led in enumerate(ledgers):
            for ci, (t, key) in enumerate(led.prefix_calls):
                calls.append((t, out[ri]["request_idx"], ci, key, ri))
        calls.sort(key=lambda c: c[:3])
        last = {}
        for t, _, _, key, ri in calls:
            led = ledgers[ri]
            prev = last.get(key)
            if prev is not None and 0 <= t - prev <= self.cost["cache_ttl_ticks"]:
                led.add("tok_cached", self.tok["stable_prefix"])
                led.lat_ms += self.tok["stable_prefix"] * self.lat["prefill_per_cached_token"]
            else:
                led.add("tok_write", self.tok["stable_prefix"])
                led.lat_ms += self.tok["stable_prefix"] * self.lat["prefill_per_uncached_token"]
            last[key] = t
        for rec, led in zip(out, ledgers):
            rec["cost"] = dict(led.c)
            rec["cu_total"] = led.total(self.cost)
            rec["latency_ms"] = led.lat_ms

    def _fields(self):
        if self.pid == "NC1":
            return ["value"]
        if self.pid == "NC2":
            return list(self.m["receipt_fields"]["B4L"])
        return list(self.rf)

    def _receipt_scalars(self, item, d):
        f = self._fields()
        n = _scalars(d.value)                                   # (a) served value
        for k in f:
            if k == "value":
                continue
            if k == "expiry_tick":
                n += 1
            elif k == "hazard_estimate":
                n += 2                                          # change count and observed age
            elif k == "all_O_results":
                n += _O_scalars(d.O, "raw")
            elif k == "all_O_results_canonical":
                n += _O_scalars(d.O, "canon")
            elif k == "all_O_results_f_columns":
                n += _O_scalars(d.O, "fcols")
            elif k == "row_versions":
                n += 2 * sum(1 for op, _, _ in d.O if op == "point_sup")     # (id, version)
            elif k == "counter_values":
                n += max(1, len(d.counters))
            elif k == "derived_from_edges":
                n += 2 if item.template == "T9_MIN_CERTIFIED" else 0       # T4 -> S_api cascade
            elif k == "witness_ids":
                n += (0 if d.witness is None else _scalars(d.witness)) + len(_witness_rows(d))
            else:
                raise KeyError(f"unknown receipt field {k}")
        if self.pid != "NC1":
            n += len(d.partitions) + 1                          # (c) R(K) state
        return n

    def _store(self, item, d, t, led, req, prev, t_origin):
        if self.pid in ("B0", "B0f"):
            return
        if req.gaps.get("D2"):
            self._put(item.item_id, t, None)       # receipt write dropped -> unvalidatable
            return
        nf = self._receipt_scalars(item, d)
        led.add("cu_receipt", self.m["cost"]["receipt_write_cu_per_field"] * nf)
        if self.pid == "B6" and item.template == "T9_MIN_CERTIFIED":
            led.add("cu_monitor", self.m["cost"]["b6_edge_maintenance_cu_per_edge_write"] * 2)
        f = set(self._fields())
        keep_O = any(k.startswith("all_O_results") for k in f)
        keep_wit = "witness_ids" in f
        keep_ctr = "counter_values" in f
        e = Entry(value=d.value,
                  witness=d.witness if keep_wit else None,
                  witness_rows=_witness_rows(d) if keep_wit else [],
                  O=d.O if keep_O else None,
                  expiry=d.expiry, partitions=d.partitions, o_partitions=d.o_partitions,
                  counters=dict(d.counters) if keep_ctr else {},
                  rk_version=d.rk_version,
                  row_versions={args: (res["_v"] if res else -1) for op, args, res in d.O if op == "point_sup"}
                  if "row_versions" in f else {},
                  t_stored=t, t_origin=t_origin, n_fields=nf, last_storage=t)
        if prev is not None:
            e.changes = prev.changes + (1 if _canon(prev.value) != _canon(d.value) else 0)
            e.age_obs = prev.age_obs + (t - prev.t_stored)
        self._put(item.item_id, t, e)

    def _put(self, iid, t, e):
        import bisect
        h = self.hist.setdefault(iid, [])
        keys = [x[0] for x in h]
        h.insert(bisect.bisect_right(keys, t), (t, e))

    def visible(self, iid, t):
        """The entry a snapshot at tick t can see: the latest one stored at or before t.
        Requests are processed in arrival order, but a long derivation (T3 API search,
        retries) can store after a later request's snapshot; that later request must not
        see a value from its own future."""
        best = None
        for ts, e in self.hist.get(iid, ()):
            if ts <= t:
                best = e
            else:
                break
        return best

    def _hold(self, item, e, rd, req, led):
        pid, t = self.pid, rd.t_snap
        if pid == "NC1":
            return True, "NC1"
        if pid == "B1":
            return (t - e.t_stored) < self.cfg["tau"], "ttl"
        if pid == "B1a":
            h = (e.changes + 1) / (e.age_obs + 1.0 / self.cfg["h0"])
            return (t - e.t_stored) < self.cfg["kappa"] / h, "ttl_adaptive"
        if pid == "B2":
            return self._b2_valid(item, e, t, led), "qcache"
        if pid in ("B3", "B4L", "NC2", "C1i"):
            mode = {"B3": "raw", "B4L": "canon", "NC2": "canon", "C1i": "fcols"}[pid]
            fresh_O = []
            self._replay(item, e, rd, fresh_O)
            return _repr_O(fresh_O, mode) == _repr_O(e.O, mode), "replay_" + mode
        if pid in ("B5", "B6"):
            return self._version_guard(item, e, rd)
        if pid == "C1":
            return T.validate_c1(item, e, rd), "C1"
        if pid == "C2":
            return T.validate_c2(item, e, rd), "C2"
        if pid == "C3":
            if T.validate_c2(item, e, rd):
                return True, "C3_fast_C2"
            fresh_O = []
            self._replay(item, e, rd, fresh_O)
            return _repr_O(fresh_O, "canon") == _repr_O(e.O, "canon"), "C3_fallback_B4L"
        raise ValueError(pid)

    def _version_guard(self, item, e, rd):
        """B5 (§7.2): version_read for every point-observed row, plus the RVC/graph-version
        covering D(c) (phantom coverage). S_api has no version counter under the primary
        regime, and D3 additionally flags it unversioned for B5 (§5.1), so B5 recomputes
        every item whose stored value has an S_api component (T3; non-empty T9). An empty
        T9 result made no API call, so its RVC check alone covers it. B6 (dependency cascade) differs only on T9: its T4
        component gets the B5 check (declared-domain RVC), and its S_api component, which
        is unversioned, is re-derived by one re-call of the stored witness at serve and an
        exact comparison of the triple (empty result: no API component)."""
        tid = item.template
        regs = rd.declared_regions(item)
        api_component = tid == "T3_EXIST_CERTIFIED" or (tid == "T9_MIN_CERTIFIED" and e.value is not None)
        if api_component and not (self.pid == "B6" and tid == "T9_MIN_CERTIFIED"):
            return False, "version_D3_api_unversioned" if self.w.flags.get("D3") else "version_api_unversioned"
        ok = True
        for sid, v in sorted(e.row_versions.items()):
            ok &= rd.version_sup(sid) == v
        if tid in T.CAT_TEMPLATES:
            ok &= rd.cat_counter(item.params["k"], regions=regs) == e.counters.get("cat_declared", e.counters.get("cat"))
        elif tid == "T6_ABSENT_OVERDUE":
            ok &= rd.inv_counter(item.params["u"]) == e.counters.get("inv")
        elif tid == "T8_PATH4":
            ok &= rd.graph_version() == e.counters.get("graph")
        if tid == "T9_MIN_CERTIFIED" and e.value is not None:     # B6 only (B5 returned above)
            if ok:
                valid, _ = rd.api(e.value[0])
                ok = bool(valid) == e.value[2]
            return ok, "cascade_T4_then_S_api"
        return ok, "version"

    def _replay(self, item, e, rd, out):
        regs = rd.declared_regions(item)
        for op, args, res in e.O:
            if op == "point_sup":
                rd.point_sup(args, O=out)
            elif op == "probe_cat":
                cat, lim, _r = args
                rd.probe_cat(cat, lim, O=out, regions=regs)
            elif op == "scan_cat":
                cat, _r = args
                rd.scan_cat(cat, O=out, regions=regs)
            elif op == "scan_inv":
                rd.scan_inv(args, O=out)
            elif op == "bfs4":
                rd.bfs4(args, O=out)
            elif op == "api":
                rd.api(args, O=out)

    def _b2_valid(self, item, e, t, led):
        """Query-result cache (§7.2 B2). Invalidated synchronously by any write to the
        referenced table (G = table) or referenced RVC range (G = range) since the entry
        was stored. One invalidation message is charged per (write, affected entry) (§8.1):
        invalidation is synchronous, so the first qualifying write removes the entry and
        later writes no longer affect it, i.e. one message per invalidated entry. Writes
        after the entry's expiry do not affect it (it is already invalid, §7.1 item 5).
        Entries never requested again are settled at the horizon (`_b2_tail`)."""
        n = self._b2_writes(item, e, min(t, e.expiry))
        if n and not e.invalidated:
            led.add("cu_monitor", self.m["cost"]["b2_invalidation_cu_per_write_entry"])
            e.invalidated = True
        return n == 0

    def _b2_writes(self, item, e, t):
        tid = item.template
        g = self.cfg["granularity"]
        w, t0 = self.w, e.t_stored
        t = int(min(t, w.T))
        if tid in T.CAT_TEMPLATES or tid == "T1_EXIST_POINT":
            if g == "table":
                n = w.table_write_count("sup", t0, t)
            else:
                k = item.params["k"]
                n = w.cat_rvc(k, t) - w.cat_rvc(k, t0)
            # Primary API regime: S_api has no version or event feed, so B2 cannot be invalidated
            # by certification changes; it stays empirical-only for T3/T9 (§7.2, §4.3a).
        elif tid == "T6_ABSENT_OVERDUE":
            if g == "table":
                n = w.table_write_count("inv", t0, t)
            else:
                n = w.rvc_at(("inv", item.params["u"]), t) - w.rvc_at(("inv", item.params["u"]), t0)
        else:
            n = w.gver.at(t) - w.gver.at(t0)        # graph: one table, one version
        return max(0, n)

    def _refresh_partitions(self, item, e, rd):
        """R(K) = partitions(O) | partitions(D(c)) at t_serve (§5.3). The receipt's observed
        partitions stay in R(K) until the receipt is replaced; D(c)'s partitions are
        recomputed when the membership version changed since the receipt."""
        tid = item.template
        dpart = None
        if tid in T.CAT_TEMPLATES:
            if rd.cat_counter(item.params["k"]) != e.rk_version:
                dpart = rd.cat_partitions(item.params["k"]) | (frozenset([API_PART]) if tid in T.API_TEMPLATES else frozenset())
        elif tid == "T8_PATH4":
            if rd.graph_version() != e.rk_version:
                dpart = frozenset(rd.bfs4(item.params["x"])[2])
        return e.partitions if dpart is None else (e.o_partitions | dpart)

    # -- main per-request execution
    def run(self):
        out, ledgers = [], []
        acquired = set()
        for req in self.w.requests:
            item = self.items[req.item_id]
            led = Ledger()
            rec = self._serve(req, item, led, acquired)
            out.append(rec)
            ledgers.append(led)
        self._settle_prefix(out, ledgers)        # sets cost, cu_total, latency_ms (§8.4: never in CU)
        # storage for every persisted entry from its write until it is superseded (or the
        # horizon), and B2 invalidation messages for entries never requested again
        tail = Ledger()
        for iid, h in self.hist.items():
            for i, (ts, e) in enumerate(h):
                if e is None:
                    continue
                end = h[i + 1][0] if i + 1 < len(h) else self.w.T
                tail.add("cu_storage", self.m["cost"]["storage_cu_per_field_per_100_ticks"] * e.n_fields
                         * max(0, end - ts) / 100.0)
                if self.pid == "B2" and not e.invalidated and self._b2_writes(self.items[iid], e, min(end, e.expiry)):
                    tail.add("cu_monitor", self.m["cost"]["b2_invalidation_cu_per_write_entry"])
        self.extra_cu = tail.total(self.cost)
        return out

    def _serve(self, req, item, led, acquired):
        """One request: up to two attempts (§4.3). Every attempt is traced (snapshot tick,
        serve tick, outcome and fence result) so the oracle can evaluate authorization per
        attempt (§12.1 E) and smoke check 9 can verify the second-change abstention."""
        principal = req.principal
        t = req.tick
        path = None
        trace, readers = [], []

        def done(action, value, t_serve, attempt, pth):
            return self._rec(req, item, action, value, t_serve, attempt, pth, trace, readers)

        for attempt in (1, 2):
            rd = Reader(self.w, t, led, self.acc, item, req, attempt, self.rt, self.lat)
            readers.append(rd)
            tr = {"attempt": attempt, "t_snap": t}
            trace.append(tr)
            stored = False
            e = self.visible(item.item_id, t)
            prev = e
            acquisition = item.item_id not in acquired
            fresh_needed = acquisition or self.pid in ("B0", "B0f") or e is None
            if not fresh_needed:
                ok, path = self._hold(item, e, rd, req, led)
                expiry_ok = (rd.clock < e.expiry) or self.pid == "NC1"
                if ok and expiry_ok:
                    stored = True
                    tr["t_origin"] = e.t_origin
                    value, parts = e.value, self._refresh_partitions(item, e, rd) if self.pid != "NC1" else e.partitions
                else:
                    fresh_needed = True
            if fresh_needed:
                # L2 (§5.2): the request-context fact is read from this attempt's request context
                d = T.derive(item, rd, ctx_fact=self.w.ctx_at(item.item_id, rd.t_snap))
                tr["t_origin"] = rd.t_snap
                if self.pid == "B0":
                    self._broad_reads(item, rd, principal)
                path = path or "recompute"
                if d.abstain:
                    acquired.add(item.item_id)
                    tr.update(t_serve=rd.clock, result="abstain_unfenceable")
                    return done("abstain", None, rd.clock, attempt, "T3_negative_unfenceable")
                # declared-domain counter for receipts (L3: declared != full)
                regs = rd.declared_regions(item)
                if regs is not None and item.template in T.CAT_TEMPLATES:
                    d.counters["cat_declared"] = rd.cat_counter(item.params["k"], regions=regs)
                self._infer(led, item, principal, rd.clock, d.evidence_rows)
                value, parts = d.value, d.partitions
            # fence: atomic V1 at t_serve vs this request's V0 (skipped only by NC1)
            t_serve = rd.clock
            tr["t_serve"] = t_serve
            fence_ok, why = True, []
            if self.pid != "NC1":
                for key, v0 in rd.deps.items():
                    led.add("qcu_fence", self.acc.get("range_version_counter", 1))
                    led.lat_ms += self.lat["version_read"]
                    if rd.dep_value(key, t_serve) != v0:
                        fence_ok = False
                        why.append("version")
                for part in parts:
                    led.lat_ms += self.lat["version_read"]
                    if self.w.acl_version(part, t_serve) != self.w.acl_version(part, rd.t_snap):
                        fence_ok = False
                        why.append("acl_version")
            # expiry for fresh results (strict except T6-true fresh equality)
            if fence_ok and not stored:
                if d.expiry_strict_fresh:
                    fence_ok = t_serve < d.expiry or d.expiry == INF
                else:
                    fence_ok = t_serve <= d.expiry
                if not fence_ok:
                    why.append("expiry")
            tr["fence_ok"] = fence_ok
            if why:
                tr["fence_fail"] = sorted(set(why))
            if fence_ok:
                if not stored:
                    acquired.add(item.item_id)
                    self._store(item, d, t_serve, led, req, prev, rd.t_snap)
                # ACL check at t_serve (NC2 skips; D4 drops -> deny)
                if self.pid != "NC2":
                    led.add("qcu_acl", self.acc["acl_check_per_partition"] * len(parts))
                    led.lat_ms += self.lat["version_read"] * len(parts)
                    if req.gaps.get("D4") or not all(principal in self.w.acl_at(pt, t_serve) for pt in parts):
                        tr["result"] = "deny"
                        return done("deny", None, t_serve, attempt, path)
                tr["result"] = "serve"
                return done("serve_stored" if stored else "serve_fresh", value, t_serve, attempt, path)
            tr["result"] = "fence_failed"
            t = max(t_serve, t) + 1   # retry from a new snapshot
        acquired.add(item.item_id)
        return done("abstain", None, t, 2, "fence_retry_failed")

    def _broad_reads(self, item, rd, principal):
        """B0 also reads the related table (manifest `broad`), but only the rows in partitions
        the requester can read at the snapshot (§5.3). The row count is the actual number of
        snapshot rows in those partitions; these reads do not affect f."""
        tid = item.template
        t = rd.t_snap
        if tid in T.CAT_TEMPLATES or tid == "T1_EXIST_POINT":
            groups = {g for g in range(8) if principal in self.w.acl_at(inv_part(g), t)}
            n = self.w.count_inv_in_groups(groups, t)
            rd.broad_scan("S_rel.invoices", self.acc["scan_per_row"] * n, n)
        elif tid in ("T6_ABSENT_OVERDUE", "T8_PATH4"):
            regs = {r for r in range(5) if principal in self.w.acl_at(sup_part(r), t)}
            n = self.w.count_sup_in_regions(regs, t)
            rd.broad_scan("S_rel.suppliers", self.acc["scan_per_row"] * n, n)

    def _rec(self, req, item, action, value, t_serve, attempt, path, trace, readers):
        return {"world": f"{self.w.cell_id}/{self.w.split}/{self.w.index:04d}", "policy": self.pid,
                "config": _canon(self.cfg), "request_idx": req.idx, "item_id": item.item_id,
                "template": item.template, "principal": req.principal, "t_req": req.tick,
                "t_serve": t_serve, "t_use": t_serve + self.m["timing"]["delta_use_ticks"],
                "action": action, "value": value, "value_hash": None if value is None else _vhash(value),
                "attempts": attempt, "path": path, "gaps": sorted(req.gaps),
                "attempt_trace": trace,
                "sources": sorted(set().union(*(r.sources for r in readers))),
                "double_charges": sum(r.double_charges for r in readers)}
