"""Oracle evaluator B (declarative): answers each query directly from the world's
time-indexed history (Timeline lookups), with its own template code written
as set/comprehension queries. Independent of oracle_a.py and templates.py.
"""


def _sup_rows(w, k, t):
    return {sid: r for sid in w.cat_rows.get(k, ()) for r in [w.sup_at(sid, t)] if r is not None and r["category"] == k}


def _eligible_sorted(w, k, t):
    return sorted((r["price"], sid) for sid, r in _sup_rows(w, k, t).items() if r["eligible"])


def _within4(w, x, t):
    level = {x}
    seen = {x}
    for _ in range(4):
        level = {d for n in level for d in w.out_edges(n, t)} - seen
        seen |= level
    return seen


def value_at(w, item, t):
    tid, p = item.template, item.params
    if tid == "T1_EXIST_POINT":
        r = w.sup_at(p["w"], t)
        v = r is not None and r["eligible"] and r["category"] == p["k"]
    elif tid == "T2_EXIST_ANY":
        v = len(_eligible_sorted(w, p["k"], t)) > 0
    elif tid == "T3_EXIST_CERTIFIED":
        v = any(w.cert_valid(sid, t) for _, sid in _eligible_sorted(w, p["k"], t))
    elif tid in ("T4_MIN_INDEXED", "T5_MIN_SCAN"):
        e = _eligible_sorted(w, p["k"], t)
        v = (e[0][1], e[0][0]) if e else None
    elif tid == "T6_ABSENT_OVERDUE":
        v = all(r["paid"] or r["due_tick"] >= t for _, r in w.inv_rows_of(p["u"], t))
    elif tid == "T7_TOP3":
        v = tuple(sid for _, sid in _eligible_sorted(w, p["k"], t)[:3])
    elif tid == "T8_PATH4":
        v = p["y"] in _within4(w, p["x"], t)
    elif tid == "T9_MIN_CERTIFIED":
        e = _eligible_sorted(w, p["k"], t)
        v = (e[0][1], e[0][0], w.cert_valid(e[0][1], t)) if e else None
    else:
        raise ValueError(tid)
    if isinstance(v, bool) or v is None:
        pass
    if "L1_extra_row" in item.latent:
        r = w.sup_at(item.latent["L1_extra_row"], t)
        v = bool(v) and r is not None and bool(r["eligible"])
    if item.latent.get("L2"):
        v = (bool(w.ctx_at(item.item_id, t)), v)
    return v


def partitions_at(w, item, t):
    tid, p = item.template, item.params
    if tid == "T1_EXIST_POINT":
        return {"sup:%d" % w.base["sup"][p["w"]]["region"]}   # region is immutable
    if tid == "T6_ABSENT_OVERDUE":
        return {"inv:%d" % (p["u"] % 8)}
    if tid == "T8_PATH4":
        return {"com:%d" % w.node_comm[n] for n in _within4(w, p["x"], t)}
    parts = {"sup:%d" % r["region"] for r in _sup_rows(w, p["k"], t).values()}
    return parts | ({"api"} if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED") else set())


def _region(w, sid, t):
    r = w.sup_at(sid, t)
    if r is not None:
        return r["region"]
    if sid in w.base["sup"]:
        return w.base["sup"][sid]["region"]
    first = next(v for v in w.sup[sid].vals if v is not None)     # region fixed at insertion
    return first["region"]


def observed_at(w, item, t):
    """Partitions of f's reads (O) at tick t, declaratively: point row, eligible probe
    prefix, full category scan, the customer's invoices, or the 4-hop neighbourhood."""
    tid, p = item.template, item.params
    if tid == "T1_EXIST_POINT":
        return {"sup:%d" % w.base["sup"][p["w"]]["region"]}
    if tid == "T6_ABSENT_OVERDUE":
        return {"inv:%d" % (r["customer"] % 8) for _, r in w.inv_rows_of(p["u"], t)}
    if tid == "T8_PATH4":
        return {"com:%d" % w.node_comm[n] for n in _within4(w, p["x"], t)}
    if tid in ("T3_EXIST_CERTIFIED", "T5_MIN_SCAN"):
        sids = list(_sup_rows(w, p["k"], t))
    else:
        sids = [sid for _, sid in _eligible_sorted(w, p["k"], t)[:4 if tid == "T7_TOP3" else 1]]
    parts = {"sup:%d" % _region(w, sid, t) for sid in sids}
    if tid == "T3_EXIST_CERTIFIED" or (tid == "T9_MIN_CERTIFIED" and sids):
        parts.add("api")
    return parts


def evaluate(w, queries, stats=None):
    """See oracle_a.evaluate for the contract (independent implementation)."""
    import time
    t_auth = 0.0
    items = {it.item_id: it for it in w.items}
    memo, omemo, out = {}, {}, {}
    for q in queries:
        it = items[q["item_id"]]
        key = (q["item_id"], q["t"])
        if key not in memo:
            memo[key] = (value_at(w, it, q["t"]), frozenset(partitions_at(w, it, q["t"])))
        to = q.get("t_origin", q["t"])
        okey = (q["item_id"], to)
        if okey not in omemo:
            omemo[okey] = frozenset(observed_at(w, it, to))
        val, parts = memo[key]
        parts = parts | omemo[okey]
        if "L1_extra_row" in it.latent:
            parts = parts | {"sup:%d" % w.base["sup"][it.latent["L1_extra_row"]]["region"]}
        c0 = time.process_time()
        auth = all(q["principal"] in w.acl_at(pt, q["t"]) for pt in parts)
        t_auth += time.process_time() - c0
        base_val = val[1] if it.latent.get("L2") else val
        answerable = auth and not (it.template == "T3_EXIST_CERTIFIED" and base_val is False)
        out[q["qid"]] = (val, auth, answerable)
    if stats is not None:
        stats.update(n_value=len(memo) + len(omemo), n_auth=len(queries), cpu_auth=t_auth)
    return out
