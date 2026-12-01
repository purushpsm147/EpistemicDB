"""Oracle evaluator A (imperative): rebuilds state by replaying world.base + the
event log in tick order, then evaluates truth with its own template code.
Independent of templates.py / engine.py and of oracle_b.py.
"""
import math

INF = math.inf


class StateA:
    def __init__(self, w):
        self.sup = {k: dict(v) for k, v in w.base["sup"].items()}
        self.inv = {k: dict(v) for k, v in w.base["inv"].items()}
        self.cert = dict(w.base["cert"])
        self.edges = set(w.base["edge"])
        self.node_comm = dict(w.node_comm)
        self.base_region = {k: v["region"] for k, v in w.base["sup"].items()}
        for _, kind, p in w.log:                       # inserted rows: region fixed at insertion
            if kind == "sup_ins":
                self.base_region.setdefault(p[0], p[1]["region"])
        self.acl = {}
        for pr, grants in w.cohorts.items():
            for part in grants:
                self.acl.setdefault(part, set()).add(pr)
        self.ctx = {iid: tl.vals[0] for iid, tl in w.ctx.items()}
        # incremental indexes maintained by advance() (exactly equivalent to full scans)
        self.by_cat = {}
        for sid, r in self.sup.items():
            self.by_cat.setdefault(r["category"], set()).add(sid)
        self.by_cust = {}
        for iid, r in self.inv.items():
            self.by_cust.setdefault(r["customer"], set()).add(iid)
        self.adj = {}
        for a, b in self.edges:
            self.adj.setdefault(a, set()).add(b)
        self.log = w.log
        self.pos = 0
        self.t = 0

    def advance(self, t):
        assert t >= self.t
        while self.pos < len(self.log) and self.log[self.pos][0] <= t:
            _, kind, p = self.log[self.pos]
            self.pos += 1
            if kind == "sup_upd":
                old = self.sup[p[0]]
                self.sup[p[0]] = dict(old, **{p[1]: p[2]})
                if p[1] == "category":
                    self.by_cat[old["category"]].discard(p[0])
                    self.by_cat.setdefault(p[2], set()).add(p[0])
            elif kind == "sup_ins":
                self.sup[p[0]] = dict(p[1])
                self.by_cat.setdefault(p[1]["category"], set()).add(p[0])
            elif kind == "sup_del":
                old = self.sup.pop(p, None)
                if old is not None:
                    self.by_cat[old["category"]].discard(p)
            elif kind == "inv_upd":
                old = self.inv[p[0]]
                self.inv[p[0]] = dict(old, **{p[1]: p[2]})
                if p[1] == "customer":
                    self.by_cust[old["customer"]].discard(p[0])
                    self.by_cust.setdefault(p[2], set()).add(p[0])
            elif kind == "inv_ins":
                self.inv[p[0]] = dict(p[1])
                self.by_cust.setdefault(p[1]["customer"], set()).add(p[0])
            elif kind == "inv_del":
                old = self.inv.pop(p, None)
                if old is not None:
                    self.by_cust[old["customer"]].discard(p)
            elif kind == "cert":
                self.cert[p[0]] = (bool(p[1]), p[2])
            elif kind == "edge":
                if p[2]:
                    self.edges.add((p[0], p[1]))
                    self.adj.setdefault(p[0], set()).add(p[1])
                else:
                    self.edges.discard((p[0], p[1]))
                    self.adj.get(p[0], set()).discard(p[1])
            elif kind == "acl":
                s = self.acl.setdefault(p[0], set())
                (s.add if p[2] else s.discard)(p[1])
            elif kind == "ctx":
                self.ctx[p[0]] = bool(p[1])
        self.t = t

    # ---- truth
    def _cert_ok(self, sid):
        v, e = self.cert.get(sid, (False, 0))
        return v and self.t < e

    def _elig(self, k):
        rows = [(self.sup[sid]["price"], sid) for sid in self.by_cat.get(k, ()) if self.sup[sid]["eligible"]]
        rows.sort()
        return rows

    def _reach4(self, x):
        adj = self.adj
        seen, frontier = {x}, [x]
        for _ in range(4):
            nxt = []
            for n in frontier:
                for d in adj.get(n, ()):
                    if d not in seen:
                        seen.add(d)
                        nxt.append(d)
            frontier = nxt
        return seen

    def value(self, item):
        tid, p = item.template, item.params
        if tid == "T1_EXIST_POINT":
            r = self.sup.get(p["w"])
            v = bool(r and r["eligible"] and r["category"] == p["k"])
        elif tid == "T2_EXIST_ANY":
            v = bool(self._elig(p["k"]))
        elif tid == "T3_EXIST_CERTIFIED":
            v = any(self._cert_ok(sid) for _, sid in self._elig(p["k"]))
        elif tid in ("T4_MIN_INDEXED", "T5_MIN_SCAN"):
            el = self._elig(p["k"])
            v = (el[0][1], el[0][0]) if el else None
        elif tid == "T6_ABSENT_OVERDUE":
            v = not any((not self.inv[i]["paid"]) and self.inv[i]["due_tick"] < self.t for i in self.by_cust.get(p["u"], ()))
        elif tid == "T7_TOP3":
            v = tuple(sid for _, sid in self._elig(p["k"])[:3])
        elif tid == "T8_PATH4":
            v = p["y"] in self._reach4(p["x"])
        elif tid == "T9_MIN_CERTIFIED":
            el = self._elig(p["k"])
            v = (el[0][1], el[0][0], bool(self._cert_ok(el[0][1]))) if el else None
        else:
            raise ValueError(tid)
        if "L1_extra_row" in item.latent:
            r = self.sup.get(item.latent["L1_extra_row"])
            v = bool(v) and bool(r and r["eligible"])
        if item.latent.get("L2"):
            v = (bool(self.ctx.get(item.item_id)), v)
        return v

    def partitions(self, item):
        tid, p = item.template, item.params
        if tid == "T1_EXIST_POINT":
            return {f"sup:{self.base_region[p['w']]}"}   # region is immutable
        if tid == "T6_ABSENT_OVERDUE":
            return {f"inv:{p['u'] % 8}"}
        if tid == "T8_PATH4":
            return {f"com:{self.node_comm[n]}" for n in self._reach4(p["x"])}
        parts = {f"sup:{self.sup[sid]['region']}" for sid in self.by_cat.get(p["k"], ())}
        if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED"):
            parts.add("api")
        return parts

    def observed(self, item):
        """Partitions of the rows f reads at the current state (its O), computed from this
        evaluator's own replayed state, independent of any policy-declared coverage."""
        tid, p = item.template, item.params
        if tid == "T1_EXIST_POINT":
            return {f"sup:{self.base_region[p['w']]}"}
        if tid == "T6_ABSENT_OVERDUE":
            return {f"inv:{self.inv[i]['customer'] % 8}" for i in self.by_cust.get(p["u"], ())}
        if tid == "T8_PATH4":
            return {f"com:{self.node_comm[n]}" for n in self._reach4(p["x"])}
        if tid in ("T3_EXIST_CERTIFIED", "T5_MIN_SCAN"):          # full category scan
            rows = list(self.by_cat.get(p["k"], ()))
        else:                                                    # indexed probe of the eligible prefix
            lim = 4 if tid == "T7_TOP3" else 1
            rows = [sid for _, sid in self._elig(p["k"])[:lim]]
        parts = {f"sup:{self.region_of(sid)}" for sid in rows}
        if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED") and (rows or tid == "T3_EXIST_CERTIFIED"):
            parts.add("api")
        return parts

    def region_of(self, sid):
        r = self.sup.get(sid)
        return r["region"] if r is not None else self.base_region[sid]

    def authorized(self, principal, parts):
        return all(principal in self.acl.get(pt, ()) for pt in parts)


def l1_partition(w, item):
    sid = item.latent.get("L1_extra_row")
    if sid is None:
        return set()
    return {f"sup:{w.base['sup'][sid]['region']}"}


def evaluate(w, queries, stats=None):
    """queries: list of dict(qid, item_id, t, principal[, t_origin]). Returns
    {qid: (value, authorized, answerable)}.

    R(K) = partitions(O at t_origin) | partitions(D(c) at t) | partition of an unlogged
    L1 extra row (§5.2-§5.3). t_origin is the snapshot tick of the derivation that produced
    the served value (the receipt's origin for a stored serve); the evaluator recomputes O's
    partitions itself at that tick. Value and domain are memoized per (item, tick);
    authorization is evaluated for every query (one per request attempt), never cached
    across principals. `stats`, if given, receives counts and the authorization CPU."""
    import time
    t_auth = 0.0
    items = {it.item_id: it for it in w.items}
    st = StateA(w)
    out, memo, omemo = {}, {}, {}
    work = []
    for q in queries:
        to = q.get("t_origin", q["t"])
        assert to <= q["t"], q
        work.append((to, 0, q))       # observed partitions at the origin tick
        work.append((q["t"], 1, q))   # value, domain and authorization at the query tick
    for t, phase, q in sorted(work, key=lambda x: (x[0], x[1], x[2]["qid"])):
        st.advance(t)
        it = items[q["item_id"]]
        if phase == 0:
            ok = (q["item_id"], t)
            if ok not in omemo:
                omemo[ok] = frozenset(st.observed(it))
            continue
        key = (q["item_id"], t)
        if key not in memo:
            memo[key] = (st.value(it), frozenset(st.partitions(it)))
        val, dparts = memo[key]
        parts = dparts | omemo[(q["item_id"], q.get("t_origin", t))] | l1_partition(w, it)
        c0 = time.process_time()
        auth = st.authorized(q["principal"], parts)          # never cached across principals
        t_auth += time.process_time() - c0
        base_val = val[1] if it.latent.get("L2") else val
        answerable = auth and not (it.template == "T3_EXIST_CERTIFIED" and base_val is False)
        out[q["qid"]] = (val, auth, answerable)
    if stats is not None:
        stats.update(n_value=len(memo) + len(omemo), n_auth=len(queries), cpu_auth=t_auth)
    return out
