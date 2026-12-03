"""Event generation (protocol §3.6, addendum: targeted events are oracle-labelled,
never assumed material). Event *rates* come from calibration (Stage B) or are
passed explicitly in tests."""


def _active_rows_sup(w, cat):
    return [sid for sid in sorted(w.cat_rows.get(cat, ()))
            if w.sup[sid].last() is not None and w.sup[sid].last()["category"] == cat]


def _new_sup_id(w):
    return max(w.sup) + 1


def _new_inv_id(w):
    return max(w.inv) + 1


def _cur_min(w, cat):
    el = sorted((r["price"], sid) for sid in _active_rows_sup(w, cat)
                for r in [w.sup[sid].last()] if r["eligible"])
    return el


def targeted(w, item, rng, t):
    """Primitive events intended to change c*(item); materiality decided by the oracle."""
    tid, p = item.template, item.params
    if tid == "T1_EXIST_POINT":
        r = w.sup[p["w"]].last()
        if r is not None:
            return [("sup_upd", (p["w"], "eligible", not r["eligible"]))]
        return []
    if tid in ("T2_EXIST_ANY", "T4_MIN_INDEXED", "T5_MIN_SCAN", "T7_TOP3", "T9_MIN_CERTIFIED", "T3_EXIST_CERTIFIED"):
        cat = p["k"]
        el = _cur_min(w, cat)
        phantom_share = w.flags["cell"].get("targets", {}).get("insert_delete_share_of_material",
                        w.flags["cell"].get("targets", {}).get("phantom_or_time_share_of_material", 0.3))
        if el and not rng.bernoulli(phantom_share):
            price, sid = el[0]
            if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED") and rng.bernoulli(0.5):
                v, e = w.cert[sid].last()
                return [("cert", (sid, not v, e if v else t + rng.randint(50, 500)))]
            if tid == "T2_EXIST_ANY":
                return [("sup_upd", (sid, "eligible", False))]
            second = el[1][0] if len(el) > 1 else price
            return [("sup_upd", (sid, "price", round(second + 1 + rng.random() * 10, 2)))]
        # phantom insert (cheaper eligible) or delete
        if el and rng.bernoulli(0.3):
            return [("sup_del", el[0][1])]
        nid = _new_sup_id(w)
        base_price = el[0][0] if el else 50.0
        rec = dict(category=cat, region=rng.randint(0, 4), price=round(max(0.01, base_price - 1 - rng.random()), 2),
                   eligible=True, rating=rng.randint(1, 5), notes=rng.random_string(16))
        evs = [("sup_ins", (nid, rec))]
        evs.append(("cert", (nid, rng.bernoulli(0.7), t + rng.randint(1, 600))))
        return evs
    if tid == "T6_ABSENT_OVERDUE":
        u = p["u"]
        rows = [iid for iid in sorted(w.cust_rows.get(u, ()))
                if w.inv[iid].last() is not None and w.inv[iid].last()["customer"] == u]
        unpaid = [iid for iid in rows if not w.inv[iid].last()["paid"]]
        r = rng.random()
        if r < 0.4 and unpaid:
            return [("inv_upd", (rng.choice(unpaid), "due_tick", max(0, t - 1)))]
        if r < 0.7:
            nid = _new_inv_id(w)
            rec = dict(customer=u, group=u % 8, amount=100.0, due_tick=max(0, t - 1), paid=False,
                       notes=rng.random_string(16))
            return [("inv_ins", (nid, rec))]
        overdue = [iid for iid in unpaid if w.inv[iid].last()["due_tick"] < t]
        if overdue:
            return [("inv_upd", (rng.choice(overdue), "paid", True))]
        return []
    if tid == "T8_PATH4":
        x, y = p["x"], p["y"]
        outs = sorted(d for d in w.out_cand.get(x, ()) if w.edge[(x, d)].last())
        if outs and rng.bernoulli(0.5):
            return [("edge", (x, rng.choice(outs), False))]
        return [("edge", (x, y, True))] if x != y else []
    return []


# g_fcol_random (manifest events.generators.g_fcol_random: kinds [insert, delete,
# f_column_update]). The manifest gives no kind shares, so kinds are drawn uniformly, and an
# update picks uniformly among the template family's updatable f-columns (key field
# included, so key moves are generated and both old/new range counters move, §3.5 item 4).
SUP_UPD_COLS = ("category", "eligible", "price")
INV_UPD_COLS = ("customer", "paid", "due_tick")


def fcol_random(w, item, rng, t):
    p = item.params
    kind = ("insert", "delete", "update")[rng.randint(0, 2)]
    if "k" in p:
        rows = _active_rows_sup(w, p["k"])
        if kind == "insert" or not rows:
            nid = _new_sup_id(w)
            ref = w.sup[rows[0]].last()["price"] if rows else 50.0
            rec = dict(category=p["k"], region=rng.randint(0, 4), price=round(max(0.01, ref * (0.5 + rng.random())), 2),
                       eligible=rng.bernoulli(0.6), rating=rng.randint(1, 5), notes=rng.random_string(16))
            return [("sup_ins", (nid, rec)), ("cert", (nid, rng.bernoulli(0.7), t + rng.randint(1, 600)))]
        sid = rng.choice(rows)
        if kind == "delete":
            return [("sup_del", sid)]
        r = w.sup[sid].last()
        col = SUP_UPD_COLS[rng.randint(0, 2)]
        if col == "category":
            new = rng.randint(0, 18)
            return [("sup_upd", (sid, "category", new if new < r["category"] else new + 1))]
        if col == "eligible":
            return [("sup_upd", (sid, "eligible", not r["eligible"]))]
        return [("sup_upd", (sid, "price", round(max(0.01, r["price"] * (0.9 + 0.3 * rng.random())), 2)))]
    if "u" in p:
        rows = [iid for iid in sorted(w.cust_rows.get(p["u"], ()))
                if w.inv[iid].last() is not None and w.inv[iid].last()["customer"] == p["u"]]
        if kind == "insert" or not rows:
            nid = _new_inv_id(w)
            rec = dict(customer=p["u"], group=p["u"] % 8, amount=100.0, due_tick=t + rng.randint(-100, 500),
                       paid=rng.bernoulli(0.7), notes=rng.random_string(16))
            return [("inv_ins", (nid, rec))]
        iid = rng.choice(rows)
        if kind == "delete":
            return [("inv_del", iid)]
        r = w.inv[iid].last()
        col = INV_UPD_COLS[rng.randint(0, 2)]
        if col == "customer":
            new = rng.randint(0, 398)
            return [("inv_upd", (iid, "customer", new if new < r["customer"] else new + 1))]
        if col == "paid":
            return [("inv_upd", (iid, "paid", not r["paid"]))]
        return [("inv_upd", (iid, "due_tick", max(0, r["due_tick"] + rng.randint(-200, 200))))]
    if "x" in p:
        # graph f-columns are (src, dst): an edge insert or delete; "update" moves an edge's dst
        s_ = rng.randint(0, len(w.node_comm) - 1)
        outs = sorted(d for d in w.out_cand.get(s_, ()) if w.edge[(s_, d)].last())
        d = rng.randint(0, len(w.node_comm) - 1)
        if kind == "delete" and outs:
            return [("edge", (s_, rng.choice(outs), False))]
        if kind == "update" and outs and d != s_ and not (w.edge.get((s_, d)) and w.edge[(s_, d)].last()):
            return [("edge", (s_, rng.choice(outs), False)), ("edge", (s_, d, True))]
        return [("edge", (s_, d, True))] if d != s_ else []
    return []


def nonf_random(w, item, rng, t):
    """g_nonf_random: kinds [notes_update, rating_update] (invoices have no rating)."""
    p = item.params
    if "k" in p:
        rows = _active_rows_sup(w, p["k"])
        if not rows:
            return []
        sid = rng.choice(rows)
        if rng.bernoulli(0.5):
            return [("sup_upd", (sid, "rating", rng.randint(1, 5)))]
        return [("sup_upd", (sid, "notes", rng.random_string(16)))]
    if "u" in p:
        rows = [iid for iid in sorted(w.cust_rows.get(p["u"], ()))
                if w.inv[iid].last() is not None and w.inv[iid].last()["customer"] == p["u"]]
        return [("inv_upd", (rng.choice(rows), "notes", rng.random_string(16)))] if rows else []
    return []


# Race injection (§6.1 "race rate per window": 0.01 primary, 0.05 in P12; §5.3 revocation
# race). Interpretation recorded for director confirmation: a "window" is a request
# attempt's validation window (t_val0, t_serve] for the template's fresh derivation, whose
# length d is fixed by manifest read_ticks (scan 1, S_api call 2; point/index/counter/graph
# reads 0). Attempt 1's window is (t, t+d]; the retry's is (t+d+1, t+2d+1]. Each window
# independently receives one race event with probability race_rate. Templates with d = 0
# have empty windows and get no races (their share is reported). In cells with ACL churn
# (P12) a race toggles one principal on one partition of R(K) (revocation race, caught by
# the fence's acl_version comparison); elsewhere it is one g_fcol_random write on the
# item's domain.
# Nominal, policy-independent window lengths (accepted in review 6116095070). T3's d = 3 is
# explicitly nominal (scan 1 + first API call 2), not its actual sequential duration; the
# realized overlap of races with actual attempt windows is reported (smoke.race_overlap).
WINDOW = {"T3_EXIST_CERTIFIED": 3, "T5_MIN_SCAN": 1, "T6_ABSENT_OVERDUE": 1, "T9_MIN_CERTIFIED": 2}


def race_schedule(w, m, cell, slots, rng, sz):
    rate = cell.get("race_rate_per_window", m["primary_defaults"]["race_rate_per_window"])
    items = {it.item_id: it for it in w.items}
    out = {}
    n_win = n_race = 0
    for idx, t, iid in slots:
        d = WINDOW.get(items[iid].template, 0)
        if d == 0:
            continue
        n_win += 1
        for start in (t, t + d + 1):
            if rng.bernoulli(rate):
                tick = start + rng.randint(1, d)
                if tick <= sz["ticks"]:
                    out.setdefault(tick, []).append(iid)
                    n_race += 1
    w.flags["races"] = {"rate_per_window": rate, "requests_with_nonempty_window": n_win, "race_events": n_race,
                        "nominal_window_ticks": dict(WINDOW),
                        "race_ticks": sorted((t, iid) for t, iids in out.items() for iid in iids)}
    return out


def _race_event(w, item, rng, t, acl_race):
    if acl_race:
        from .requests import generation_partitions
        parts = sorted(generation_partitions(w, item, t))
        if not parts:
            return []
        part = rng.choice(parts)
        pr = rng.choice(w.principals)
        return [("acl", (part, pr, pr not in w.acl[part].last()))]
    return fcol_random(w, item, rng, t)


def run_events(w, m, cell, rates, rng, sz, races=None):
    r_mat, r_f, r_nonf = rates.get("r_mat", 0.0), rates.get("r_f", 0.0), rates.get("r_nonf", rates.get("r_f", 0.0))
    churn = cell.get("acl_churn", m["primary_defaults"]["acl_churn"])
    parts = sorted(w.acl)
    items = w.items
    items_by_id = {it.item_id: it for it in items}
    acl_race = any(churn.get(k, 0.0) for k in ("revoke", "grant"))
    for t in range(1, sz["ticks"] + 1):
        for _ in range(rng.poisson(r_mat)):
            it = items[rng.randint(0, len(items) - 1)]
            for kind, pl in targeted(w, it, rng, t):
                w.apply(t, kind, pl)
        for _ in range(rng.poisson(r_f)):
            it = items[rng.randint(0, len(items) - 1)]
            for kind, pl in fcol_random(w, it, rng, t):
                w.apply(t, kind, pl)
        for _ in range(rng.poisson(r_nonf)):
            it = items[rng.randint(0, len(items) - 1)]
            for kind, pl in nonf_random(w, it, rng, t):
                w.apply(t, kind, pl)
        for iid in (races or {}).get(t, ()):
            for kind, pl in _race_event(w, items_by_id[iid], rng, t, acl_race):
                w.apply(t, kind, pl)
        # ACL churn (P12): per-tick rates derived from per-item-interval rates
        lam_rev = churn.get("revoke", 0.0) * len(items) / max(1, sz["ticks"]) * 5
        lam_gr = churn.get("grant", 0.0) * len(items) / max(1, sz["ticks"]) * 5
        for _ in range(rng.poisson(lam_rev)):
            part = rng.choice(parts)
            cur = sorted(w.acl[part].last())
            if cur:
                w.apply(t, "acl", (part, rng.choice(cur), False))
        for _ in range(rng.poisson(lam_gr)):
            part = rng.choice(parts)
            w.apply(t, "acl", (part, rng.choice(w.principals), True))
