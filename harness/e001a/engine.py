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
    KEYS = ("qcu_read", "qcu_fence", "qcu_acl", "tok_uncached", "tok_cached", "tok_write", "tok_out",
            "cu_receipt", "cu_storage", "cu_monitor")

    def __init__(self):
        self.c = {k: 0.0 for k in self.KEYS}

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


# ---------------------------------------------------------------- reader
class Reader:
    API = API_PART

    def __init__(self, world, t0, ledger, acc, item, request, attempt, read_ticks):
        self.w, self.t_snap, self.clock, self.led, self.acc = world, t0, t0, ledger, acc
        self.item, self.req, self.attempt, self.rt = item, request, attempt, read_ticks
        self.deps = {}
        self.cache = {}
        self._nops = 0

    # -- helpers
    def _charge(self, key, qcu):
        if key in self.cache:
            return False
        self.led.add("qcu_read", qcu)
        return True

    def declared_regions(self, item):
        om = item.latent.get("L3_omit_region")
        return None if om is None else tuple(r for r in range(5) if r != om)

    def part_of_sup(self, sid, rec=None):
        if rec is None:
            tl = self.w.sup.get(sid)
            rec = next((v for v in reversed(tl.vals) if v is not None), None) if tl else None
        return sup_part(rec["region"]) if rec else sup_part(0)

    def part_of_cust(self, u):
        return inv_part(u % 8)

    def _nondet(self, n):
        self._nops += 1
        h = hashlib.sha256(f"{self.req.idx}|{self.attempt}|{self._nops}".encode()).digest()
        return (h[0] / 256.0) < self.w.flags.get("nondeterministic_order", 0.3) and n > 1, h

    # -- relational reads (snapshot at t_snap)
    def point_sup(self, sid, O=None, unlogged=False):
        key = ("point_sup", sid)
        self._charge(key, self.acc["point"])
        rec = self.w.sup_at(sid, self.t_snap)
        self.cache[key] = rec
        if not unlogged:
            self.deps[("sup_v", sid)] = rec["_v"] if rec else -1
            if O is not None:
                O.append(("point_sup", sid, rec))
        return rec

    def point_inv(self, iid):
        key = ("point_inv", iid)
        self._charge(key, self.acc["point"])
        rec = self.w.inv_at(iid, self.t_snap)
        self.cache[key] = rec
        self.deps[("inv_v", iid)] = rec["_v"] if rec else -1
        return rec

    def version_sup(self, sid):
        self.led.add("qcu_read", self.acc["version_read"])
        rec = self.w.sup_at(sid, self.t_snap)
        self.deps[("sup_v", sid)] = rec["_v"] if rec else -1
        return rec["_v"] if rec else -1

    def probe_cat(self, cat, limit, O=None, regions=None):
        key = ("probe_cat", cat, limit, regions)
        rows = self.cache.get(key)
        if rows is None:
            rs = self.w.sup_rows_in_cat(cat, self.t_snap, regions)
            rows = T._elig_order(rs)[:limit]
            self.led.add("qcu_read", self.acc["indexed_probe_base"] + self.acc["indexed_probe_per_row"] * len(rows))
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
            self.led.add("qcu_read", q)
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
            self.led.add("qcu_read", self.acc["scan_per_row"] * len(rows))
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
        rows = [(iid, r) for iid, r in self.w.inv_rows_of(cust, self.t_snap)
                if not r["paid"] and r["due_tick"] < self.clock][:1]
        self.led.add("qcu_read", self.acc["indexed_probe_base"] + self.acc["indexed_probe_per_row"] * len(rows))
        self.deps[("inv", cust)] = self.w.rvc_at(("inv", cust), self.t_snap)
        return rows

    def cat_counter(self, cat, regions=None):
        self.led.add("qcu_read", self.acc["range_version_counter"])
        v = self.w.cat_rvc(cat, self.t_snap, regions)
        self.deps[("cat", cat, regions)] = v
        return v

    def inv_counter(self, cust):
        self.led.add("qcu_read", self.acc["range_version_counter"])
        v = self.w.rvc_at(("inv", cust), self.t_snap)
        self.deps[("inv", cust)] = v
        return v

    cat_counter_value = cat_counter
    inv_counter_value = inv_counter

    def graph_version(self):
        self.led.add("qcu_read", self.acc["graph_version"])
        v = self.w.gver.at(self.t_snap)
        self.deps[("graph",)] = v
        return v

    graph_version_value = graph_version

    def edge_exists(self, s, d):
        self.led.add("qcu_read", self.acc["point"])
        self.deps[("graph",)] = self.w.gver.at(self.t_snap)
        return self.w.edge_at(s, d, self.t_snap)

    def bfs4(self, x, O=None):
        key = ("bfs4", x)
        if key in self.cache:
            reach, parent, comms = self.cache[key]
        else:
            reach, parent, frontier = {x}, {}, [x]
            for _ in range(4):
                nxt = []
                for n in frontier:
                    self.led.add("qcu_read", self.acc["graph_neighbours"])
                    for d in self.w.out_edges(n, self.t_snap):
                        if d not in reach:
                            reach.add(d)
                            parent[d] = n
                            nxt.append(d)
                frontier = nxt
            comms = {com_part(self.w.node_comm[n]) for n in reach}
            self.cache[key] = (reach, parent, comms)
        self.deps[("graph",)] = self.w.gver.at(self.t_snap)
        if O is not None:
            O.append(("bfs4", x, sorted(reach)))
        return reach, parent, comms

    def cat_partitions(self, cat):
        key = ("member_cat", cat)
        if key not in self.cache:
            self.led.add("qcu_read", 2.0)
            self.cache[key] = frozenset(sup_part(r["region"]) for _, r in self.w.sup_rows_in_cat(cat, self.t_snap))
        self.deps[("cat", cat, None)] = self.w.cat_rvc(cat, self.t_snap)
        return self.cache[key]

    # -- API (non-snapshot, issued last, state at completion tick)
    def api(self, sid, O=None):
        key = ("api", sid, self.clock)
        self.clock += self.rt["api_point"]
        self.led.add("qcu_read", self.acc["api_point"])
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
    value: object
    witness: object
    witness_rows: list
    O: list
    expiry: float
    partitions: frozenset
    counters: dict
    t_stored: int
    n_fields: int
    last_storage: int
    versions: dict = field(default_factory=dict)
    changes: int = 0
    age_obs: int = 0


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


def _repr_O(O, mode):
    out = []
    for op, args, res in O:
        if mode == "raw":
            out.append([op, args, res])
        else:
            r = res
            if op in ("scan_cat", "scan_inv"):
                r = sorted(res, key=lambda x: x[0])
            if mode == "fcols" and op in ("scan_cat", "scan_inv"):
                r = [[i, {k: v for k, v in rec.items() if k not in ("_v", "notes", "rating", "amount")}]
                     for i, rec in r]
            if mode == "fcols" and op == "point_sup" and res:
                r = {k: v for k, v in res.items() if k not in ("_v", "notes", "rating")}
            out.append([op, args, r])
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
        self.entries = {}
        self.prefix_last = {}
        self.cohort_of = {}
        for cname, c in m["acl"]["cohorts"].items():
            for p in c["principals"]:
                self.cohort_of[p] = cname
        rf = m["receipt_fields"].get(policy, [])
        self.rf = rf if isinstance(rf, list) else [rf]
        self.items = {it.item_id: it for it in world.items}
        self.extra_cu = 0.0

    # -- inference with identical cache model for all policies
    def _infer(self, led, item, principal, t, evidence_rows):
        key = (item.template, self.cohort_of[principal])
        last = self.prefix_last.get(key)
        if last is not None and t - last <= self.cost["cache_ttl_ticks"]:
            led.add("tok_cached", self.tok["stable_prefix"])
        else:
            led.add("tok_write", self.tok["stable_prefix"])   # replaces uncached price (no double count)
        self.prefix_last[key] = t
        led.add("tok_uncached", min(evidence_rows, self.tok["evidence_row_cap"]) * self.tok["evidence_per_row"]
                + self.tok["question"])
        led.add("tok_out", self.tok["output"])

    def _n_fields(self, d):
        n = 0
        for f in self.rf:
            if f.startswith("all_O_results"):
                n += max(1, len(d.O))
            else:
                n += 1
        return n

    def _store(self, item, d, t, led, req, prev):
        if self.pid in ("B0", "B0f"):
            return
        if req.gaps.get("D2"):
            self.entries.pop(item.item_id, None)   # receipt write dropped -> unvalidatable
            return
        nf = self._n_fields(d)
        led.add("cu_receipt", self.m["cost"]["receipt_write_cu_per_field"] * nf)
        if self.pid == "B6" and item.template == "T9_MIN_CERTIFIED":
            led.add("cu_monitor", self.m["cost"]["b6_edge_maintenance_cu_per_edge_write"] * 2)
        e = Entry(d.value, d.witness, _witness_rows(d), d.O, d.expiry, d.partitions, dict(d.counters), t, nf, t)
        if prev is not None:
            e.changes = prev.changes + (1 if _canon(prev.value) != _canon(d.value) else 0)
            e.age_obs = prev.age_obs + (t - prev.t_stored)
        self.entries[item.item_id] = e

    def _storage(self, e, t, led):
        dt = max(0, t - e.last_storage)
        led.add("cu_storage", self.m["cost"]["storage_cu_per_field_per_100_ticks"] * e.n_fields * dt / 100.0)
        e.last_storage = t

    # -- policy hold decision on a stored entry (charges its own reads)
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
            if item.template in T.API_TEMPLATES and e.value not in (None,):
                return False, "version_unversioned_api"
            ok = True
            for sid in e.witness_rows:
                if item.template in ("T1_EXIST_POINT", "T2_EXIST_ANY", "T4_MIN_INDEXED", "T7_TOP3"):
                    pass
            for op, args, res in e.O:
                if op == "point_sup":
                    ok &= rd.version_sup(args) == (res["_v"] if res else -1)
            tid = item.template
            if tid in T.CAT_TEMPLATES:
                ok &= rd.cat_counter(item.params["k"], regions=rd.declared_regions(item)) == \
                    e.counters.get("cat_declared", e.counters.get("cat"))
            elif tid == "T6_ABSENT_OVERDUE":
                ok &= rd.inv_counter(item.params["u"]) == e.counters.get("inv")
            elif tid == "T8_PATH4":
                ok &= rd.graph_version() == e.counters.get("graph")
            return ok, "version"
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
        tid = item.template
        g = self.cfg["granularity"]
        w = self.w
        if tid in T.CAT_TEMPLATES or tid == "T1_EXIST_POINT":
            if g == "table":
                changed = w.table_writes("sup", e.t_stored, t) or (tid in T.API_TEMPLATES and w.table_writes("api", e.t_stored, t))
            else:
                k = item.params["k"]
                changed = (w.cat_rvc(k, t) != w.cat_rvc(k, e.t_stored)) or \
                    (tid in T.API_TEMPLATES and w.table_writes("api", e.t_stored, t))
        elif tid == "T6_ABSENT_OVERDUE":
            if g == "table":
                changed = w.table_writes("inv", e.t_stored, t)
            else:
                changed = w.rvc_at(("inv", item.params["u"]), t) != w.rvc_at(("inv", item.params["u"]), e.t_stored)
        else:
            changed = w.gver.at(t) != w.gver.at(e.t_stored)
        if changed:
            led.add("cu_monitor", self.m["cost"]["b2_invalidation_cu_per_write_entry"])
        return not changed

    def _refresh_partitions(self, item, e, rd):
        tid = item.template
        if tid in T.CAT_TEMPLATES:
            if rd.cat_counter(item.params["k"]) != e.counters.get("cat"):
                return rd.cat_partitions(item.params["k"]) | (frozenset([API_PART]) if tid in T.API_TEMPLATES else frozenset())
        elif tid == "T8_PATH4":
            if rd.graph_version() != e.counters.get("graph"):
                return frozenset(rd.bfs4(item.params["x"])[2])
        return e.partitions

    # -- main per-request execution
    def run(self):
        out = []
        acquired = set()
        for req in self.w.requests:
            item = self.items[req.item_id]
            led = Ledger()
            rec = self._serve(req, item, led, acquired)
            rec["cost"] = dict(led.c)
            rec["cu_total"] = led.total(self.cost)
            out.append(rec)
        # residual storage for live entries until end of horizon
        tail = Ledger()
        for e in self.entries.values():
            self._storage(e, self.w.T, tail)
        self.extra_cu = tail.total(self.cost)
        return out

    def _serve(self, req, item, led, acquired):
        principal = req.principal
        t = req.tick
        prev = self.entries.get(item.item_id)
        if prev is not None:
            self._storage(prev, t, led)
        path = None
        for attempt in (1, 2):
            rd = Reader(self.w, t, led, self.acc, item, req, attempt, self.rt)
            stored = False
            e = self.entries.get(item.item_id)
            acquisition = item.item_id not in acquired
            fresh_needed = acquisition or self.pid in ("B0", "B0f") or e is None
            if not fresh_needed:
                ok, path = self._hold(item, e, rd, req, led)
                expiry_ok = (rd.clock < e.expiry) or self.pid == "NC1"
                if ok and expiry_ok:
                    stored = True
                    value, parts = e.value, self._refresh_partitions(item, e, rd) if self.pid != "NC1" else e.partitions
                else:
                    fresh_needed = True
            if fresh_needed:
                d = T.derive(item, rd, ctx_fact=self.w.ctx_at(item.item_id, 0))
                if self.pid == "B0":
                    self._broad_reads(item, rd, principal)
                path = path or "recompute"
                if d.abstain:
                    acquired.add(item.item_id)
                    return self._rec(req, item, "abstain", None, rd.clock, attempt, "T3_negative_unfenceable")
                # declared-domain counter for receipts (L3: declared != full)
                regs = rd.declared_regions(item)
                if regs is not None and item.template in T.CAT_TEMPLATES:
                    d.counters["cat_declared"] = rd.cat_counter(item.params["k"], regions=regs)
                self._infer(led, item, principal, rd.clock, d.evidence_rows)
                value, parts = d.value, d.partitions
            # fence: atomic V1 at t_serve vs this request's V0 (skipped only by NC1)
            t_serve = rd.clock
            fence_ok = True
            if self.pid != "NC1":
                for key, v0 in rd.deps.items():
                    led.add("qcu_fence", self.acc.get("range_version_counter", 1))
                    if rd.dep_value(key, t_serve) != v0:
                        fence_ok = False
                for part in parts:
                    if self.w.acl_version(part, t_serve) != self.w.acl_version(part, rd.t_snap):
                        fence_ok = False
            # expiry for fresh results (strict except T6-true fresh equality)
            if fence_ok and not stored:
                if d.expiry_strict_fresh:
                    fence_ok = t_serve < d.expiry or d.expiry == INF
                else:
                    fence_ok = t_serve <= d.expiry
            if fence_ok:
                if not stored:
                    acquired.add(item.item_id)
                    self._store(item, d, t_serve, led, req, prev)
                # ACL check at t_serve (NC2 skips; D4 drops -> deny)
                if self.pid != "NC2":
                    led.add("qcu_acl", self.acc["acl_check_per_partition"] * len(parts))
                    if req.gaps.get("D4") or not all(principal in self.w.acl_at(pt, t_serve) for pt in parts):
                        return self._rec(req, item, "deny", None, t_serve, attempt, path)
                return self._rec(req, item, "serve_stored" if stored else "serve_fresh", value, t_serve, attempt, path)
            t = max(t_serve, t) + 1   # retry from a new snapshot
        acquired.add(item.item_id)
        return self._rec(req, item, "abstain", None, t, 2, "fence_retry_failed")

    def _broad_reads(self, item, rd, principal):
        """B0 reads the related table too, but only in partitions the requester may read."""
        tid = item.template
        if tid in T.CAT_TEMPLATES or tid == "T1_EXIST_POINT":
            grants = [g for g in range(8) if principal in self.w.acl_at(inv_part(g), rd.t_snap)]
            n = sum(1 for iid in range(min(len(self.w.inv), 5000)) if (iid % 8) in grants) // 8
            self.led_add(rd, self.acc["scan_per_row"] * n)
        elif tid == "T6_ABSENT_OVERDUE":
            regs = [r for r in range(5) if principal in self.w.acl_at(sup_part(r), rd.t_snap)]
            self.led_add(rd, self.acc["scan_per_row"] * 100 * len(regs) // 5)

    @staticmethod
    def led_add(rd, q):
        rd.led.add("qcu_read", q)

    def _rec(self, req, item, action, value, t_serve, attempt, path):
        return {"world": f"{self.w.cell_id}/{self.w.split}/{self.w.index:04d}", "policy": self.pid,
                "config": _canon(self.cfg), "request_idx": req.idx, "item_id": item.item_id,
                "template": item.template, "principal": req.principal, "t_req": req.tick,
                "t_serve": t_serve, "t_use": t_serve + self.m["timing"]["delta_use_ticks"],
                "action": action, "value": value, "value_hash": None if value is None else _vhash(value),
                "attempts": attempt, "path": path, "gaps": sorted(req.gaps)}
