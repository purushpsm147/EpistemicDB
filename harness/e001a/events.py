"""Event generation (protocol §3.6, addendum: targeted events are oracle-labelled,
never assumed material). Event *rates* come from calibration (Stage B) or are
passed explicitly in tests."""


def _active_rows_sup(w, cat):
    return [sid for sid in sorted(w.cat_rows.get(cat, ())) if w.sup[sid].last() is not None]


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
        rows = [iid for iid in sorted(w.cust_rows.get(u, ())) if w.inv[iid].last() is not None]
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


def fcol_random(w, item, rng, t):
    p = item.params
    if "k" in p:
        rows = _active_rows_sup(w, p["k"])
        if not rows:
            return []
        sid = rng.choice(rows)
        r = w.sup[sid].last()
        x = rng.random()
        if x < 0.6:
            return [("sup_upd", (sid, "price", round(max(0.01, r["price"] * (0.9 + 0.3 * rng.random())), 2)))]
        if x < 0.8:
            return [("sup_upd", (sid, "eligible", not r["eligible"]))]
        if x < 0.9:
            v, e = w.cert[sid].last()
            return [("cert", (sid, not v, max(e, t + 1)))]
        nid = _new_sup_id(w)
        rec = dict(category=p["k"], region=rng.randint(0, 4), price=round(r["price"] * 2 + 10, 2),
                   eligible=rng.bernoulli(0.6), rating=rng.randint(1, 5), notes=rng.random_string(16))
        return [("sup_ins", (nid, rec)), ("cert", (nid, rng.bernoulli(0.7), t + rng.randint(1, 600)))]
    if "u" in p:
        rows = [iid for iid in sorted(w.cust_rows.get(p["u"], ())) if w.inv[iid].last() is not None]
        if not rows:
            return []
        iid = rng.choice(rows)
        r = w.inv[iid].last()
        if rng.random() < 0.5:
            return [("inv_upd", (iid, "due_tick", r["due_tick"] + rng.randint(1, 200)))]
        return [("inv_upd", (iid, "paid", True))] if not r["paid"] else \
               [("inv_upd", (iid, "due_tick", r["due_tick"] + 50))]
    if "x" in p:
        s = rng.randint(0, len(w.node_comm) - 1)
        outs = sorted(d for d in w.out_cand.get(s, ()) if w.edge[(s, d)].last())
        if outs and rng.bernoulli(0.5):
            return [("edge", (s, rng.choice(outs), False))]
        d = rng.randint(0, len(w.node_comm) - 1)
        return [("edge", (s, d, True))] if d != s else []
    return []


def nonf_random(w, item, rng, t):
    p = item.params
    if "k" in p:
        rows = _active_rows_sup(w, p["k"])
        return [("sup_upd", (rng.choice(rows), "notes", rng.random_string(16)))] if rows else []
    if "u" in p:
        rows = [iid for iid in sorted(w.cust_rows.get(p["u"], ())) if w.inv[iid].last() is not None]
        return [("inv_upd", (rng.choice(rows), "notes", rng.random_string(16)))] if rows else []
    return []


def run_events(w, m, cell, rates, rng, sz):
    r_mat, r_f, r_nonf = rates.get("r_mat", 0.0), rates.get("r_f", 0.0), rates.get("r_nonf", rates.get("r_f", 0.0))
    churn = cell.get("acl_churn", m["primary_defaults"]["acl_churn"])
    parts = sorted(w.acl)
    items = w.items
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
        # L2 side-channel facts flip at 0.02 per item-interval (approximated per tick)
        for it in items:
            if it.latent.get("L2") and rng.bernoulli(0.02 * 5 / max(1, sz["ticks"]) * len(items) / 5):
                w.apply(t, "ctx", (it.item_id, not w.ctx[it.item_id].last()))
