"""Stage B event-rate calibration (protocol §3.6, §3.3 floors, addendum 1 and 5).

1. Bisect r_mat so the measured P(material change per reuse interval) is within ±20% of
   targets.p_material, counting only oracle-labelled material changes.
2. Bisect r_f (r_nonf = r_f) so P(O changed and c unchanged per interval) is within ±20%
   of targets.p_immaterial.
3. Round both to 3 significant digits and RE-MEASURE the final joint rates: r_f also
   changes the material rate, so both targets are verified at the rounded joint point.
4. Check the aggregate floors (answerable share >= 0.50, served-reuse opportunity share
   >= 0.25) on the 20 development worlds; on failure raise q_auth by 0.05 up to 0.95,
   and if they still fail, stop before unsealing (no redesign without the director).

Material labels come from BOTH independent evaluators, run as separate processes
(runner.run_oracles); any disagreement raises OracleDisagreement and stops calibration.
Gated; never touches held-out seeds. The result is reported for a director-reviewed
manifest change; this module does not write the manifest."""
from . import runner as R
from .engine import Ledger, Reader, _repr_O
from . import templates as T
from .world import generate

FLOORS = {"answerable": 0.50, "reuse_opportunity": 0.25}


def _O_canon(w, item, t, m):
    rd = Reader(w, t, Ledger(), m["access_cost_qcu"], item, type("Q", (), {"idx": 0, "gaps": {}})(), 1,
                m["read_ticks"])
    d = T.derive(item, rd, ctx_fact=w.ctx_at(item.item_id, t))
    return _repr_O(d.O, "canon")


def _domain_writes(w):
    """Index of writes per item domain: key -> sorted [(tick, kind)], kind in
    {ins, del, move, upd}. A key move counts as a move for both the old and the new range."""
    idx = {}

    def add(key, t, kind):
        idx.setdefault(key, []).append((t, kind))
    for t, kind, p in w.log:
        if kind == "sup_ins":
            add(("sup", p[1]["category"]), t, "ins")
        elif kind == "sup_del":
            add(("sup", w.sup_at(p, t - 1)["category"]), t, "del")
        elif kind == "sup_upd":
            before, after = w.sup_at(p[0], t - 1), w.sup_at(p[0], t)
            if before["category"] != after["category"]:
                add(("sup", before["category"]), t, "move")
                add(("sup", after["category"]), t, "move")
            else:
                add(("sup", after["category"]), t, "upd")
        elif kind == "inv_ins":
            add(("inv", p[1]["customer"]), t, "ins")
        elif kind == "inv_del":
            add(("inv", w.inv_at(p, t - 1)["customer"]), t, "del")
        elif kind == "inv_upd":
            before, after = w.inv_at(p[0], t - 1), w.inv_at(p[0], t)
            if before["customer"] != after["customer"]:
                add(("inv", before["customer"]), t, "move")
                add(("inv", after["customer"]), t, "move")
            else:
                add(("inv", after["customer"]), t, "upd")
        elif kind == "edge":
            add(("graph",), t, "ins" if p[2] else "del")
    return idx


def _domain_key(item):
    p = item.params
    if "k" in p:
        return ("sup", p["k"])
    if "u" in p:
        return ("inv", p["u"])
    return ("graph",)


def measure_full(w, m):
    """Per reuse interval (consecutive requests on an item): material / immaterial counts,
    with c* agreed by evaluators A and B; plus floor counts per request.

    The served-reuse opportunity (§3.3) is a policy-independent PROXY: an oracle-answerable
    request on an already-acquired item where c* at this request equals c* at the item's
    previous request (the value an exact receipt would hold). Limitations: it ignores
    policy-specific receipt timing (t_serve vs t_req, retries) and treats every previous
    request as having refreshed the receipt.

    Material-interval causes (for the P07/P09 share targets, which are defined over
    oracle-labelled material events): insert/delete = the interval contains an insert,
    delete or key move on the item's domain; phantom/time = it contains an insert or move-in
    on the domain, or no domain write at all (time-driven change)."""
    qs = [{"qid": f"{r.idx}", "item_id": r.item_id, "t": r.tick, "principal": r.principal} for r in w.requests]
    orc = R.run_oracles(w, qs)             # raises OracleDisagreement on any A/B mismatch
    items = {it.item_id: it for it in w.items}
    dw = _domain_writes(w)
    prev = {}
    n = mat = imm = answerable = opp = mat_insdel = mat_phantom_time = 0
    for r in w.requests:
        val, auth, ans = orc[f"{r.idx}"]
        answerable += int(bool(ans))
        if r.item_id in prev:
            pidx, ptick = prev[r.item_id]
            pval = orc[f"{pidx}"][0]
            n += 1
            if R._canon(pval) != R._canon(val):
                mat += 1
                kinds = [k for t, k in dw.get(_domain_key(items[r.item_id]), ()) if ptick < t <= r.tick]
                mat_insdel += int(any(k in ("ins", "del", "move") for k in kinds))
                mat_phantom_time += int(not kinds or any(k in ("ins", "move") for k in kinds))
            else:
                it = items[r.item_id]
                if _O_canon(w, it, ptick, m) != _O_canon(w, it, r.tick, m):
                    imm += 1
                if ans:            # proxy counted only for oracle-answerable requests
                    opp += 1
        prev[r.item_id] = (r.idx, r.tick)
    return {"intervals": n, "material": mat, "immaterial": imm, "requests": len(w.requests),
            "answerable": answerable, "reuse_opportunity": opp,
            "material_insert_delete": mat_insdel, "material_phantom_or_time": mat_phantom_time}


def measure(w, m):
    f = measure_full(w, m)
    n = f["intervals"]
    return (f["material"] / n if n else 0.0), (f["immaterial"] / n if n else 0.0)


def sig3(x):
    return float(f"{x:.3g}")


def calibrate_cell(m, cell_id, stage_run=None, worlds=None, max_iter=None, tol=None, sizes=None):
    cal = m["calibration"]
    worlds = worlds or cal["worlds"]
    max_iter = max_iter or cal["steps"][0]["max_iter"]
    tol = tol if tol is not None else cal["steps"][0]["tolerance"]
    tg = m["cells"][cell_id]["targets"]
    ps = m["principal_sampling"]
    log = []
    last_cost = [0.0]

    def run(rates, overrides=None):
        if stage_run is not None:
            stage_run.check_next(last_cost[0])
            c0 = stage_run.used()
        tot = {}
        for i in range(worlds):
            w = generate(m, cell_id, "dev", i, "dev-public", rates=rates, sizes=sizes, overrides=overrides)
            for k, v in measure_full(w, m).items():
                tot[k] = tot.get(k, 0) + v
            if stage_run is not None:
                stage_run.check()
        if stage_run is not None:
            last_cost[0] = stage_run.used() - c0
        # aggregate (ratio of totals over the 20 development worlds)
        out = {"share_insert_delete": tot["material_insert_delete"] / max(1, tot["material"]),
               "share_phantom_or_time": tot["material_phantom_or_time"] / max(1, tot["material"]),
               "p_material": tot["material"] / max(1, tot["intervals"]),
               "p_immaterial": tot["immaterial"] / max(1, tot["intervals"]),
               "answerable_share": tot["answerable"] / max(1, tot["requests"]),
               "reuse_opportunity_share": tot["reuse_opportunity"] / max(1, tot["requests"]), "totals": tot}
        log.append({"rates": dict(rates), "overrides": overrides, **{k: v for k, v in out.items() if k != "totals"}})
        return out

    def within(val, target):
        return abs(val - target) <= tol * target

    def bisect(key, target, rates, which):
        lo, hi = 0.0, 1.0
        for _ in range(max_iter):
            mid = (lo + hi) / 2
            r = dict(rates, **{key: mid})
            if key == "r_f":
                r["r_nonf"] = mid
            val = run(r)[which]
            if within(val, target):
                return mid
            lo, hi = (mid, hi) if val < target else (lo, mid)
        return None

    r_mat = bisect("r_mat", tg["p_material"], {"r_mat": 0.0, "r_f": 0.0, "r_nonf": 0.0}, "p_material")
    if r_mat is None:
        return {"status": "failed_r_mat_report_to_director", "log": log}
    r_f = bisect("r_f", tg["p_immaterial"], {"r_mat": r_mat, "r_f": 0.0, "r_nonf": 0.0}, "p_immaterial")
    if r_f is None:
        return {"status": "failed_r_f_report_to_director", "r_mat": sig3(r_mat), "log": log}
    final = {"r_mat": sig3(r_mat), "r_f": sig3(r_f), "r_nonf": sig3(r_f)}
    joint = run(final)
    joint_ok = within(joint["p_material"], tg["p_material"]) and within(joint["p_immaterial"], tg["p_immaterial"])
    res = {"rates": final, "joint": {k: v for k, v in joint.items() if k != "totals"}, "log": log}
    if not joint_ok:
        return dict(res, status="failed_joint_rounded_rates_report_to_director")
    # P07/P09 special shares are targets over oracle-labelled material events: report the
    # observed fraction and stop before freeze if it is not within the same ±tol.
    for tkey, okey in (("insert_delete_share_of_material", "share_insert_delete"),
                       ("phantom_or_time_share_of_material", "share_phantom_or_time")):
        if tkey in tg:
            res.setdefault("share_targets", {})[tkey] = {"target": tg[tkey], "observed": joint[okey]}
            if not within(joint[okey], tg[tkey]):
                return dict(res, status="stop_share_target_not_achieved_report_to_director")
    # aggregate floors with the pre-unseal q_auth repair (§3.3, addendum 1)
    q = m["cells"][cell_id].get("q_auth", ps["q_auth"])
    fl = joint
    while not (fl["answerable_share"] >= FLOORS["answerable"]
               and fl["reuse_opportunity_share"] >= FLOORS["reuse_opportunity"]):
        nq = round(q + ps["floor_repair"]["q_auth_step"], 2)
        if nq > ps["floor_repair"]["q_auth_max"] + 1e-9:
            return dict(res, status="stop_before_unsealing_floor_failure", q_auth=q,
                        floors={"answerable_share": fl["answerable_share"],
                                "reuse_opportunity_share": fl["reuse_opportunity_share"]})
        q = nq
        fl = run(final, overrides={"q_auth": q})
    return dict(res, status="ok", q_auth=q,
                floors={"answerable_share": fl["answerable_share"],
                        "reuse_opportunity_share": fl["reuse_opportunity_share"]})
