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
        self.acl = {}
        for pr, grants in w.cohorts.items():
            for part in grants:
                self.acl.setdefault(part, set()).add(pr)
        self.ctx = {iid: tl.vals[0] for iid, tl in w.ctx.items()}
        self.log = w.log
        self.pos = 0
        self.t = 0

    def advance(self, t):
        assert t >= self.t
        while self.pos < len(self.log) and self.log[self.pos][0] <= t:
            _, kind, p = self.log[self.pos]
            self.pos += 1
            if kind == "sup_upd":
                self.sup[p[0]] = dict(self.sup[p[0]], **{p[1]: p[2]})
            elif kind == "sup_ins":
                self.sup[p[0]] = dict(p[1])
            elif kind == "sup_del":
                self.sup.pop(p, None)
            elif kind == "inv_upd":
                self.inv[p[0]] = dict(self.inv[p[0]], **{p[1]: p[2]})
            elif kind == "inv_ins":
                self.inv[p[0]] = dict(p[1])
            elif kind == "inv_del":
                self.inv.pop(p, None)
            elif kind == "cert":
                self.cert[p[0]] = (bool(p[1]), p[2])
            elif kind == "edge":
                (self.edges.add if p[2] else self.edges.discard)((p[0], p[1]))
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
        rows = [(r["price"], sid) for sid, r in self.sup.items() if r["category"] == k and r["eligible"]]
        rows.sort()
        return rows

    def _reach4(self, x):
        adj = {}
        for s, d in self.edges:
            adj.setdefault(s, []).append(d)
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
            v = not any((not r["paid"]) and r["due_tick"] < self.t for r in self.inv.values() if r["customer"] == p["u"])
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
        parts = {f"sup:{r['region']}" for r in self.sup.values() if r["category"] == p["k"]}
        if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED"):
            parts.add("api")
        return parts

    def authorized(self, principal, parts):
        return all(principal in self.acl.get(pt, ()) for pt in parts)


def evaluate(w, queries, stats=None):
    """queries: list of dict(qid, item_id, t, principal). Returns {qid: (value, authorized, answerable)}.
    Value and domain are memoized per (item, tick); authorization is evaluated for every
    query (one per request attempt), never cached across principals. `stats`, if given,
    receives counts and the CPU time spent in authorization checks."""
    import time
    t_auth = 0.0
    items = {it.item_id: it for it in w.items}
    st = StateA(w)
    out = {}
    memo = {}
    for q in sorted(queries, key=lambda q: (q["t"], q["qid"])):
        st.advance(q["t"])
        key = (q["item_id"], q["t"])
        if key not in memo:
            it = items[q["item_id"]]
            memo[key] = (st.value(it), frozenset(st.partitions(it)))
        val, parts = memo[key]
        c0 = time.process_time()
        auth = st.authorized(q["principal"], parts)          # never cached across principals
        t_auth += time.process_time() - c0
        it = items[q["item_id"]]
        base_val = val[1] if it.latent.get("L2") else val
        answerable = auth and not (it.template == "T3_EXIST_CERTIFIED" and base_val is False)
        out[q["qid"]] = (val, auth, answerable)
    if stats is not None:
        stats.update(n_value=len(memo), n_auth=len(queries), cpu_auth=t_auth)
    return out
