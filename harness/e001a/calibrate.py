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


def measure_full(w, m, reference=False, attribution=True):
    """Per reuse interval (consecutive requests on an item): material / immaterial counts,
    with c* agreed by evaluators A and B (process-separated); plus floor counts per request.

    The served-reuse opportunity (§3.3) is a policy-independent PROXY: an oracle-answerable
    request on an already-acquired item where c* at this request equals c* at the item's
    previous request (the value an exact receipt would hold). Limitations: it ignores
    policy-specific receipt timing (t_serve vs t_req, retries) and treats every previous
    request as having refreshed the receipt.

    Material-interval cause attribution (e001a.attribution; review 6134398456 rule) is
    computed only in the P07/P09 cells (share targets, no latent gaps). Its change-point c*
    values come from BOTH independent evaluators in their own processes: one batched query
    set per world (default) or one query set per interval (reference=True, unoptimized).
    O derivations are cached per (item, tick) unless reference=True. Both paths give the
    same counts by construction (tests). Flip-backs inside a segment are not observed."""
    from . import attribution as AT
    qs = [{"qid": f"{r.idx}", "item_id": r.item_id, "t": r.tick, "principal": r.principal} for r in w.requests]
    orc = R.run_oracles(w, qs)             # raises OracleDisagreement on any A/B mismatch
    items = {it.item_id: it for it in w.items}
    scoped = str(w.cell_id) in AT.SCOPE_CELLS
    evaluate_attr = scoped and attribution
    aidx = AT.domain_index(AT.event_effects(w)) if evaluate_attr else {}
    prev, ocache, material = {}, {}, []
    n = mat = imm = answerable = opp = 0

    def O_at(it, t):
        if reference:
            return _O_canon(w, it, t, m)
        key = (it.item_id, t)
        if key not in ocache:
            ocache[key] = _O_canon(w, it, t, m)
        return ocache[key]

    for r in w.requests:
        val, auth, ans = orc[f"{r.idx}"]
        answerable += int(bool(ans))
        if r.item_id in prev:
            pidx, ptick = prev[r.item_id]
            pval = orc[f"{pidx}"][0]
            n += 1
            it = items[r.item_id]
            if R._canon(pval) != R._canon(val):
                mat += 1
                material.append((it, ptick, r.tick))
            else:
                if O_at(it, ptick) != O_at(it, r.tick):
                    imm += 1
                if ans:            # proxy counted only for oracle-answerable requests
                    opp += 1
        prev[r.item_id] = (r.idx, r.tick)
    cnt = {f"{c}_{v}": 0 for c in ("insdel", "phtime") for v in ("in", "ambiguous", "out")}
    nq = 0
    if scoped and not attribution:
        # exact lazy attribution (owner/director addendum, comment 7331769835): this run's
        # decision does not use the cause bounds -> NOT EVALUATED (never reported as zero)
        return {"intervals": n, "material": mat, "immaterial": imm, "requests": len(w.requests),
                "answerable": answerable, "reuse_opportunity": opp, "attribution_queries": 0,
                "attribution_scope": 1, "attribution_evaluated": 0}
    if evaluate_attr and material:
        def vq(it, t):
            return {"qid": f"v|{it.item_id}|{t}", "item_id": it.item_id, "t": t, "principal": "p0"}
        plans = [(it, a, b, sorted(AT.plan_ticks(it, a, b, aidx))) for it, a, b in material]
        if reference:
            vals = {}
            for it, a, b, ticks in plans:
                vals.update(R.run_oracles(w, [vq(it, t) for t in ticks]))
                nq += len(ticks)
        else:
            batch = {}
            for it, a, b, ticks in plans:
                for t in ticks:
                    q = vq(it, t)
                    batch[q["qid"]] = q
            vals = R.run_oracles(w, list(batch.values()))
            nq = len(batch)
        for it, a, b, _ in plans:
            pts = AT.attribute_interval(it, a, b, aidx, lambda t, it=it: vals[f"v|{it.item_id}|{t}"][0], R._canon, w=w)
            cnt["insdel_" + AT.classify(pts, AT.SUP_CLASS)] += 1
            cnt["phtime_" + AT.classify(pts, AT.PHANTOM_TIME_CLASS)] += 1
    return {"intervals": n, "material": mat, "immaterial": imm, "requests": len(w.requests),
            "answerable": answerable, "reuse_opportunity": opp, "attribution_queries": nq,
            "attribution_scope": int(scoped), "attribution_evaluated": int(evaluate_attr), **cnt}


def measure(w, m):
    f = measure_full(w, m)
    n = f["intervals"]
    return (f["material"] / n if n else 0.0), (f["immaterial"] / n if n else 0.0)


def share_band(target, tol):
    return [target * (1 - tol), target * (1 + tol)]


def in_band(lo, hi, band, eps=1e-12):
    """Inclusive band check; eps absorbs binary rounding of the band edges (e.g. 0.7*1.2)."""
    return band[0] - eps <= lo and hi <= band[1] + eps


def sig3(x):
    return float(f"{x:.3g}")


def calibrate_cell(m, cell_id, stage_run=None, worlds=None, max_iter=None, tol=None, sizes=None, lazy=True,
                   split="dev", salt="dev-public"):
    """Stage B for one cell. lazy=True (default; exact): the P07/P09 cause attribution is
    skipped only in intermediate bisection runs, whose decisions use p_material/p_immaterial
    alone, and is fully evaluated for the final joint check and every floor-repair run.
    Skipped diagnostics are logged as "not_evaluated", never zero. lazy=False is the eager
    reference (attribution in every run); both give identical rates, statuses and every
    decision-relevant count and bound (tests). LIMITATION (review 6144518290): in skipped
    runs the attribution-only change-point queries are not issued, so an A/B evaluator
    disagreement that would occur ONLY on those queries is not observed there (both
    evaluators still label every request in every run, and the final joint and floor-repair
    checks issue the full attribution queries). Equivalence is claimed for calibration
    decisions, not for all possible diagnostic failures. split/salt default to the development
    seeds; unit tests pass a synthetic unit salt (never the study seeds)."""
    cal = m["calibration"]
    worlds = worlds or cal["worlds"]
    max_iter = max_iter or cal["steps"][0]["max_iter"]
    tol = tol if tol is not None else cal["steps"][0]["tolerance"]
    tg = m["cells"][cell_id]["targets"]
    ps = m["principal_sampling"]
    log = []
    last_cost = [0.0]
    base_cache = {}          # rate-invariant world data (base tables, items, slots, schedules), exact reuse

    def run(rates, overrides=None, attribution=True):
        if stage_run is not None:
            stage_run.check_next(last_cost[0])
            c0 = stage_run.used()
        tot = {}
        for i in range(worlds):
            w = generate(m, cell_id, split, i, salt, rates=rates, sizes=sizes, overrides=overrides,
                         base_cache=base_cache)
            for k, v in measure_full(w, m, attribution=attribution).items():
                tot[k] = tot.get(k, 0) + v
            if stage_run is not None:
                stage_run.check()
        if stage_run is not None:
            last_cost[0] = stage_run.used() - c0
        # aggregate (ratio of totals over the 20 development worlds)
        mt = max(1, tot["material"])
        # shares are evaluated only if EVERY in-scope world evaluated them (else "not_evaluated")
        evaluated = "insdel_in" in tot and tot.get("attribution_evaluated", 0) == tot.get("attribution_scope", 0)
        out = {"share_insert_delete": [tot["insdel_in"] / mt, (tot["insdel_in"] + tot["insdel_ambiguous"]) / mt]
               if evaluated else "not_evaluated",
               "share_phantom_or_time": [tot["phtime_in"] / mt, (tot["phtime_in"] + tot["phtime_ambiguous"]) / mt]
               if evaluated else "not_evaluated",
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
            val = run(r, attribution=not lazy)[which]     # bisection decisions never use cause bounds
            if within(val, target):
                return mid
            lo, hi = (mid, hi) if val < target else (lo, mid)
        return None

    return _calibrate(m, cell_id, tg, ps, run, within, bisect, log, tol)


def _calibrate(m, cell_id, tg, ps, run, within, bisect, log, tol):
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
    # P07/P09 special shares (director decision, review 6134398456): the observed share is
    # the partial-identification interval [L, U] over material intervals; the target passes
    # only if the ENTIRE interval lies inside the inclusive relative ±tol band (P07
    # 0.40-0.60, P09 0.56-0.84). A zero material denominator is inconclusive -> stop.
    for tkey, okey in (("insert_delete_share_of_material", "share_insert_delete"),
                       ("phantom_or_time_share_of_material", "share_phantom_or_time")):
        if tkey in tg:
            lo, hi = joint[okey]
            band = share_band(tg[tkey], tol)
            res.setdefault("share_targets", {})[tkey] = {"target": tg[tkey], "band": band,
                                                         "observed_bounds": [lo, hi]}
            if joint["totals"]["material"] == 0:
                return dict(res, status="stop_share_inconclusive_zero_material")
            if not in_band(lo, hi, band):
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
    # targets and floors verified JOINTLY at the final q_auth: q_auth changes only principal
    # sampling, so material/immaterial rates and share bounds must be unchanged (asserted).
    if fl is not joint:
        for k in ("p_material", "p_immaterial", "share_insert_delete", "share_phantom_or_time"):
            if fl[k] != joint[k]:
                return dict(res, status="stop_floor_repair_changed_targets", q_auth=q, changed=k)
    return dict(res, status="ok", q_auth=q,
                floors={"answerable_share": fl["answerable_share"],
                        "reuse_opportunity_share": fl["reuse_opportunity_share"]})
