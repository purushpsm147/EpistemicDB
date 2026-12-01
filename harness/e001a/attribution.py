"""Material-change cause attribution for the P07/P09 share diagnostics (Order 003-R item 3).

Two steps, both deterministic:

1. **Ordered event replay** (`event_effects`). The event log is replayed in log order from
   the base state, recording each event's PRE and POST domain keys. Snapshot differencing
   (t-1 vs t) is never used, so same-tick insert->delete or update->move sequences are
   attributed per event. Kinds:
   ins, del, upd, move_in, move_out (key moves), cert (S_api change for the supplier's
   current category), ctx (L2 context flip, item-scoped), edge_ins/edge_del (graph).
   No-op writes (setting an edge to its current state) produce no effect.

2. **Change-point attribution** (`attribute_interval`). Co-occurrence is not causation. For
   a material interval (a, b], c* is evaluated just before and at every tick carrying a
   domain effect, and at segment boundaries. A change point at an effect tick is attributed
   to the kinds of the effects at that tick (several kinds at one tick = an explicitly
   ambiguous same-tick change point). A change between effect ticks, with no domain effect
   at all, is attributed to "time" (overdue crossing or certification expiry). Changes that
   flip and flip back between evaluated ticks are invisible (only net changes per segment
   are seen); this is stated as a limitation.

An interval's causes are the list of its change points' kind-sets. For a target class S:
lower bound = intervals whose change points all lie in S; upper bound = intervals with at
least one change point intersecting S. Anything between the two is reported as ambiguous.
"""
SUP_CLASS = {"ins", "del", "move_in", "move_out"}           # P09 insert/delete share
PHANTOM_TIME_CLASS = {"ins", "move_in", "time"}             # P07 phantom-or-time share


def event_effects(w):
    """[(tick, seq, domain_key, kind)] in log order."""
    sup = {k: dict(v) for k, v in w.base["sup"].items()}
    inv = {k: dict(v) for k, v in w.base["inv"].items()}
    edges = set(w.base["edge"])
    last_cat = {k: v["category"] for k, v in sup.items()}
    out = []
    for seq, (t, kind, p) in enumerate(w.log):
        if kind == "sup_ins":
            sid, rec = p
            sup[sid] = dict(rec)
            last_cat[sid] = rec["category"]
            out.append((t, seq, ("sup", rec["category"]), "ins"))
        elif kind == "sup_del":
            pre = sup.pop(p)
            out.append((t, seq, ("sup", pre["category"]), "del"))
        elif kind == "sup_upd":
            sid, fld, val = p
            pre = sup[sid]
            post = dict(pre, **{fld: val})
            sup[sid] = post
            last_cat[sid] = post["category"]
            if fld == "category" and pre["category"] != val:
                out.append((t, seq, ("sup", pre["category"]), "move_out"))
                out.append((t, seq, ("sup", val), "move_in"))
            else:
                out.append((t, seq, ("sup", post["category"]), "upd"))
        elif kind == "inv_ins":
            iid, rec = p
            inv[iid] = dict(rec)
            out.append((t, seq, ("inv", rec["customer"]), "ins"))
        elif kind == "inv_del":
            pre = inv.pop(p)
            out.append((t, seq, ("inv", pre["customer"]), "del"))
        elif kind == "inv_upd":
            iid, fld, val = p
            pre = inv[iid]
            post = dict(pre, **{fld: val})
            inv[iid] = post
            if fld == "customer" and pre["customer"] != val:
                out.append((t, seq, ("inv", pre["customer"]), "move_out"))
                out.append((t, seq, ("inv", val), "move_in"))
            else:
                out.append((t, seq, ("inv", post["customer"]), "upd"))
        elif kind == "edge":
            s, d, exists = p
            if exists and (s, d) not in edges:
                edges.add((s, d))
                out.append((t, seq, ("graph",), "edge_ins"))
            elif not exists and (s, d) in edges:
                edges.discard((s, d))
                out.append((t, seq, ("graph",), "edge_del"))
        elif kind == "cert":
            sid = p[0]
            cat = sup[sid]["category"] if sid in sup else last_cat.get(sid)
            if cat is not None:
                out.append((t, seq, ("sup", cat), "cert"))
        elif kind == "ctx":
            out.append((t, seq, ("ctx", p[0]), "ctx"))
    return out


def domain_index(effects):
    idx = {}
    for t, seq, key, kind in effects:
        idx.setdefault(key, []).append((t, kind))
    return idx


def domain_keys(item):
    p = item.params
    keys = [("sup", p["k"])] if "k" in p else [("inv", p["u"])] if "u" in p else [("graph",)]
    if item.latent.get("L2"):
        keys.append(("ctx", item.item_id))
    return keys


def attribute_interval(item, a, b, idx, value_at, canon):
    """Change points in (a, b]: list of frozensets of kinds (or {"time"})."""
    by_tick = {}
    for key in domain_keys(item):
        for t, k in idx.get(key, ()):
            if a < t <= b:
                by_tick.setdefault(t, set()).add(k)
    points = []
    v_prev, t_prev = canon(value_at(a)), a
    for et in sorted(by_tick):
        if et - 1 > t_prev:
            v_before = canon(value_at(et - 1))
            if v_before != v_prev:
                points.append(frozenset({"time"}))
        else:
            v_before = v_prev
        v_after = canon(value_at(et))
        if v_after != v_before:
            points.append(frozenset(by_tick[et]))
        v_prev, t_prev = v_after, et
    if b > t_prev and canon(value_at(b)) != v_prev:
        points.append(frozenset({"time"}))
    return points


def classify(points, cls):
    """('in' | 'out' | 'ambiguous') of an interval's change points with respect to class cls."""
    if not points:
        return "out"           # material but no net change point seen (flip/flip-back within a segment)
    if all(p <= cls for p in points):
        return "in"
    if any(p & cls for p in points):
        return "ambiguous"
    return "out"
