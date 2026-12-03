"""Material-change cause attribution for the P07/P09 share diagnostics (Order 003-R item 3).

SCOPE OF CLAIMS (Order 003-R3 item 4): the [lower, upper] bounds are a CONSERVATIVE
OBSERVED-CHANGE ATTRIBUTION over net c* changes at evaluated ticks. They are partial
identification, not full causal identification: unobserved flip-backs, co-occurring
writes and unresolved causes are bounded, never resolved.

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


TIME_DEPENDENT = {"T6_ABSENT_OVERDUE": "due_crossing", "T3_EXIST_CERTIFIED": "cert_expiry",
                  "T9_MIN_CERTIFIED": "cert_expiry"}
SCOPE_CELLS = ("P07", "P09")       # cells with material-share targets and no latent gaps


def domain_keys(item):
    p = item.params
    keys = [("sup", p["k"])] if "k" in p else [("inv", p["u"])] if "u" in p else [("graph",)]
    if item.latent.get("L2"):
        keys.append(("ctx", item.item_id))
    return keys


def effect_ticks(item, a, b, idx):
    by_tick = {}
    for key in domain_keys(item):
        for t, k in idx.get(key, ()):
            if a < t <= b:
                by_tick.setdefault(t, set()).add(k)
    return by_tick


def plan_ticks(item, a, b, idx):
    """Every tick whose c* the attribution of (a, b] may need: a, b, and for each effect
    tick et both et-1 and et. A superset of what attribute_interval reads, so batching these
    queries gives exactly the same result as lazy evaluation."""
    ticks = {a, b}
    for et in effect_ticks(item, a, b, idx):
        ticks.add(et)
        if et - 1 > a:
            ticks.add(et - 1)
    return ticks


def time_crossing_possible(w, item, t):
    """Can time alone change c* at tick t (state otherwise fixed)? T6: an unpaid invoice of
    the customer with due_tick == t-1 (it becomes overdue at t) in the state at t-1 or t.
    T3/T9: a certification of a category-k supplier with expiry == t at t-1 or t. Other
    templates are time-invariant. Used only to rule OUT time at a write tick."""
    tid, p = item.template, item.params
    if tid == "T6_ABSENT_OVERDUE":
        for tt in (t - 1, t):
            for _, r in w.inv_rows_of(p["u"], tt):
                if not r["paid"] and r["due_tick"] == t - 1:
                    return True
        return False
    if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED"):
        for tt in (t - 1, t):
            for sid, _ in w.sup_rows_in_cat(p["k"], tt):
                for tc in (t - 1, t):
                    if w.cert_at(sid, tc)[1] == t:
                        return True
        return False
    return False


def attribute_interval(item, a, b, idx, value_at, canon, w=None):
    """Change points in (a, b]: list of frozensets of possible causes.
    - change at an effect tick et: the effect kinds at et, plus "time" when the template is
      time-dependent and a time crossing at et cannot be ruled out (w given);
    - change between effect ticks: "time" for time-dependent templates (T6 due crossing,
      T3/T9 certification expiry), otherwise "unresolved" (no identified cause).
    value_at(t) returns c* at t (agreed by both evaluators in calibration)."""
    by_tick = effect_ticks(item, a, b, idx)
    timed = item.template in TIME_DEPENDENT
    between = "time" if timed else "unresolved"
    points = []
    v_prev, t_prev = canon(value_at(a)), a
    for et in sorted(by_tick):
        if et - 1 > t_prev:
            v_before = canon(value_at(et - 1))
            if v_before != v_prev:
                points.append(frozenset({between}))
        else:
            v_before = v_prev
        v_after = canon(value_at(et))
        if v_after != v_before:
            causes = set(by_tick[et])
            if timed and (w is None or time_crossing_possible(w, item, et)):
                causes.add("time")
            points.append(frozenset(causes))
        v_prev, t_prev = v_after, et
    if b > t_prev and canon(value_at(b)) != v_prev:
        points.append(frozenset({between}))
    return points


def classify(points, cls):
    """('in' | 'out' | 'ambiguous') with respect to target class cls (director rule, review
    6134398456): lower bound ('in') only if every change point's possible causes all lie in
    cls and none is unresolved; upper bound if any change point has a possible cause in cls
    or an unresolved cause. 'out' otherwise. An interval with no detected net change point
    cannot occur for a material interval (the evaluated chain from a to b must change)."""
    if not points:
        return "ambiguous"
    if all(p <= cls and "unresolved" not in p for p in points):
        return "in"
    if any((p & cls) or "unresolved" in p for p in points):
        return "ambiguous"
    return "out"
