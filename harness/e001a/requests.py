"""Request generation and principal sampling (protocol §3.3 as amended by
binding addendum 1)."""
from .world import Request, sup_part, inv_part, com_part, API_PART


def generation_partitions(w, item, t):
    """R(K) over the FULL state at generation time (generator-side, for sampling only),
    including the partition of an unlogged L1 extra row (f reads it)."""
    parts = _gen_parts(w, item, t)
    sid = item.latent.get("L1_extra_row")
    if sid is not None:
        parts = parts | {sup_part(w.base["sup"][sid]["region"])}
    return parts


def _gen_parts(w, item, t):
    tid, p = item.template, item.params
    if tid == "T1_EXIST_POINT":
        r = w.sup_at(p["w"], t) or w.base["sup"].get(p["w"])
        return {sup_part(r["region"])}
    if tid == "T6_ABSENT_OVERDUE":
        return {inv_part(p["u"] % 8)}
    if tid == "T8_PATH4":
        seen, frontier = {p["x"]}, [p["x"]]
        for _ in range(4):
            nxt = []
            for n in frontier:
                for d in w.out_edges(n, t):
                    if d not in seen:
                        seen.add(d)
                        nxt.append(d)
            frontier = nxt
        return {com_part(w.node_comm[n]) for n in seen}
    parts = {sup_part(r["region"]) for _, r in w.sup_rows_in_cat(p["k"], t)}
    if tid in ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED"):
        parts.add(API_PART)
    return parts


def draw_request_slots(w, rng, sz):
    """Pass 1 (requests stream): arrival ticks and items (Zipf(1.0) popularity, Poisson-like
    uniform arrivals over the horizon). Principals are assigned in pass 2, after the event
    log exists, because principal sampling depends on the ACL state at the request tick."""
    ticks = sorted(rng.randint(1, sz["ticks"] - 30) for _ in range(sz["requests"]))
    order = list(range(len(w.items)))
    rng.shuffle(order)
    weights = [1.0 / (i + 1) for i in range(len(order))]
    total = sum(weights)
    cum, acc = [], 0.0
    for wgt in weights:
        acc += wgt / total
        cum.append(acc)
    import bisect
    return [(idx, t, w.items[order[min(bisect.bisect_left(cum, rng.random()), len(order) - 1)]].item_id)
            for idx, t in enumerate(ticks)]


def make_requests(w, m, cell, slots, rng, gap_rng, sz):
    """Pass 2: principal sampling (addendum 1) and detectable-gap flags."""
    ps = m["principal_sampling"]
    q_auth = cell.get("q_auth", ps["q_auth"])
    det = cell.get("detectable_gaps", m["primary_defaults"]["detectable_gaps"])
    readable_counts = {p: 0 for p in w.principals}
    for it in w.items:
        parts = generation_partitions(w, it, 0)
        for pr in w.principals:
            if parts <= w.cohorts[pr]:
                readable_counts[pr] += 1
    w.flags["per_principal_readable_item_share"] = {pr: c / len(w.items) for pr, c in readable_counts.items()}
    items = {it.item_id: it for it in w.items}
    for idx, t, iid in slots:
        item = items[iid]
        parts = generation_partitions(w, item, t)
        A = [pr for pr in w.principals if all(pr in w.acl_at(pt, t) for pt in parts)]
        comp = [pr for pr in w.principals if pr not in A]
        if not A:
            principal = rng.choice(w.principals)          # addendum 1: uniform, expected deny
        elif comp and not rng.bernoulli(q_auth):
            principal = rng.choice(comp)
        else:
            principal = rng.choice(A)
        gaps = {}
        if gap_rng.bernoulli(det.get("D1", 0.0)):
            gaps["D1"] = True
        if gap_rng.bernoulli(det.get("D2", 0.0)):
            gaps["D2"] = True
        if gap_rng.bernoulli(det.get("D4", 0.0)):
            gaps["D4"] = True
        w.requests.append(Request(idx, t, item.item_id, principal, gaps))
    w.flags["D3"] = bool(det.get("D3", False))
