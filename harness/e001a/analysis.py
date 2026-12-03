"""Deterministic analysis (protocol §9-§11 + addendum 4).

World is the independence unit. CPCA is a ratio of totals. Safety screens use
exact world-level Clopper-Pearson bounds (never bootstrap). Zero-denominator
bootstrap replicates are an analysis blocker (addendum 4), not discarded."""
from math import comb

from .rng import Rng


class AnalysisBlocker(Exception):
    pass


def cp_upper(x, n, alpha=0.05):
    """One-sided (1-alpha) exact Clopper-Pearson upper bound for x/n."""
    if n <= 0:
        raise ValueError("n must be positive")
    if x >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        cdf = sum(comb(n, k) * mid ** k * (1 - mid) ** (n - k) for k in range(x + 1))
        if cdf > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def common_screen(world_aggs):
    """world_aggs: list of per-world dicts for one policy. Pass iff 0 worlds with any
    outcome 2, outcome 4 or U. Returns (passed, failing_worlds, cp_upper_bound)."""
    fails = sum(1 for a in world_aggs if a["o"][2] or a["o"][4] or a["U"])
    return fails == 0, fails, cp_upper(fails, len(world_aggs))


def s2_screen(world_aggs, min_evidence=50, rate=0.01, cp_max=0.10):
    ev = [a for a in world_aggs if (a["o"][1] + a["o"][2]) > 0]
    n_ev = len(ev)
    if n_ev < min_evidence:
        return False, {"n_ev": n_ev, "reason": "below_min_evidence"}
    x = sum(1 for a in ev if a["o"][2] / (a["o"][1] + a["o"][2]) > rate)
    ub = cp_upper(x, n_ev)
    ok = ub <= cp_max and all(a["o"][4] == 0 for a in world_aggs) and all(a["U"] == 0 for a in world_aggs)
    return ok, {"n_ev": n_ev, "failing": x, "cp_upper": ub}


def s2_dev_filter(world_aggs):
    """Addendum: S2 development SELECTION filter (not certification): >=17/20 evidence
    worlds, 0 failing evidence worlds, 0 fresh-error worlds, 0 U."""
    ev = [a for a in world_aggs if (a["o"][1] + a["o"][2]) > 0]
    if len(ev) < 17:
        return False
    if any(a["o"][2] / (a["o"][1] + a["o"][2]) > 0.01 for a in ev):
        return False
    return all(a["o"][4] == 0 and a["U"] == 0 for a in world_aggs)


def cpca(world_aggs):
    cu = sum(a["cu"] for a in world_aggs)
    ca = sum(a["CA"] for a in world_aggs)
    if ca == 0:
        return None
    return cu / ca


def rates(world_aggs):
    R = sum(a["R"] for a in world_aggs)
    ca = sum(a["CA"] for a in world_aggs)
    unwarranted = sum(a["o"][6] for a in world_aggs)
    return ca / R, unwarranted / R


def _fast_columns(xs, ys, stat):
    """Columns for the exactly-equivalent fast path of the three ratio statistics used by
    the analysis (Order 003-R: efficient, identical analysis). Integer counts give identical
    ratios in any order; CU (float) is summed in the same resampled order as the generic
    path, so every replicate is bit-identical."""
    if stat is saving_stat:
        return "saving", [a["cu"] for a in xs], [a["CA"] for a in xs], [a["cu"] for a in ys], [a["CA"] for a in ys]
    if stat is d_ca_stat:
        return "ratio", [a["CA"] for a in xs], [a["R"] for a in xs], [a["CA"] for a in ys], [a["R"] for a in ys]
    if stat is d_ab_stat:
        return "ratio", [a["o"][6] for a in xs], [a["R"] for a in xs], [a["o"][6] for a in ys], [a["R"] for a in ys]
    return None


def paired_bootstrap(xs, ys, stat, resamples, seed):
    """xs, ys: per-world aggregates (same world order). stat(xs_sample, ys_sample) -> float.
    Returns sorted replicate list; raises AnalysisBlocker on undefined replicate."""
    n = len(xs)
    assert n == len(ys) and n > 0
    rng = Rng(seed)
    out = []
    cols = _fast_columns(xs, ys, stat)
    if cols is not None:
        kind, xn, xd, yn, yd = cols
        for _ in range(resamples):
            idx = [rng.randint(0, n - 1) for _ in range(n)]
            if kind == "saving":
                cx, ax = sum(xn[i] for i in idx), sum(xd[i] for i in idx)
                cy, ay = sum(yn[i] for i in idx), sum(yd[i] for i in idx)
                if ax == 0 or ay == 0:
                    raise AnalysisBlocker("zero-denominator bootstrap replicate (addendum 4): cell inconclusive")
                v = 1.0 - (cx / ax) / (cy / ay)
            else:
                v = sum(xn[i] for i in idx) / sum(xd[i] for i in idx) - sum(yn[i] for i in idx) / sum(yd[i] for i in idx)
            out.append(v)
        out.sort()
        return out
    for _ in range(resamples):
        idx = [rng.randint(0, n - 1) for _ in range(n)]
        v = stat([xs[i] for i in idx], [ys[i] for i in idx])
        if v is None:
            raise AnalysisBlocker("zero-denominator bootstrap replicate (addendum 4): cell inconclusive")
        out.append(v)
    out.sort()
    return out


def saving_stat(c1, ystar):
    a, b = cpca(c1), cpca(ystar)
    if a is None or b is None:
        return None
    return 1.0 - a / b


def one_sided_lower(reps, level):
    return reps[int((1 - level) * len(reps))]


def one_sided_upper(reps, level):
    return reps[min(len(reps) - 1, int(level * len(reps)))]


def d_ca_stat(xs, ys):
    return rates(xs)[0] - rates(ys)[0]


def d_ab_stat(xs, ys):
    return rates(xs)[1] - rates(ys)[1]


def matched_utility(x_aggs, y_aggs, resamples, seed, margin=0.005):
    """Non-inferiority on correct-authorized rate and unwarranted abstention (both one-sided 95%)."""
    r1 = paired_bootstrap(x_aggs, y_aggs, d_ca_stat, resamples, seed)
    r2 = paired_bootstrap(x_aggs, y_aggs, d_ab_stat, resamples, seed ^ 0xABCDEF)
    return one_sided_lower(r1, 0.95) >= -margin and one_sided_upper(r2, 0.95) <= margin


def h1_cell(c1_aggs, ystar_aggs, b0f_aggs, resamples=10000, seed=1, level=0.99375):
    """Primary contrast for one cell (§10.3 + addendum 4). Returns a dict with status in
    {supported, no_meaningful_effect, fail_to_reject, ineligible, inconclusive}."""
    c1_ok, _, _ = common_screen(c1_aggs)
    y_ok, _, _ = common_screen(ystar_aggs)
    if not (c1_ok and y_ok):
        return {"status": "ineligible", "c1_screen": c1_ok, "comparator_screen": y_ok}
    if not (matched_utility(c1_aggs, b0f_aggs, resamples, seed) and matched_utility(ystar_aggs, b0f_aggs, resamples, seed + 1)
            and matched_utility(c1_aggs, ystar_aggs, resamples, seed + 2)):
        return {"status": "ineligible", "reason": "utility"}
    try:
        reps = paired_bootstrap(c1_aggs, ystar_aggs, saving_stat, resamples, seed + 3)
    except AnalysisBlocker as e:
        return {"status": "inconclusive", "reason": str(e)}
    lo, hi = one_sided_lower(reps, level), one_sided_upper(reps, level)
    point = saving_stat(c1_aggs, ystar_aggs)
    if lo > 0.10:
        st = "supported"
    elif hi <= 0.10:
        st = "no_meaningful_effect"
    else:
        st = "fail_to_reject"
    return {"status": st, "point": point, "lower": lo, "upper": hi}


def decide(cells):
    """cells: {cell_id: h1_cell result} for P01-P08 -> list of fired decision labels (§11)."""
    conclusive = {c: r for c, r in cells.items() if r["status"] in ("supported", "no_meaningful_effect", "fail_to_reject")}
    supported = [c for c, r in conclusive.items() if r["status"] == "supported"]
    nme = [c for c, r in conclusive.items() if r["status"] == "no_meaningful_effect"]
    fired = []
    if supported:
        fired.append(("H1_supported", sorted(supported)))
        if set(supported) <= {"P05", "P06", "P07", "P08"}:
            fired.append(("K3", sorted(supported)))
    else:
        if len(conclusive) == 8 and len(nme) == 8:
            fired.append(("K1", []))
        elif nme:
            fired.append(("K1-N", sorted(nme)))
        else:
            fired.append(("K1'", []))
    return fired


def k2(s2_results, h1_supported):
    """s2_results: {cell: dict(candidate_pass, comparator_pass, lower)}; Bonferroni-8 adjusted lower bounds."""
    if h1_supported:
        return None
    cells = [c for c, r in s2_results.items() if r["candidate_pass"] and r["comparator_pass"] and r["lower"] > 0.10]
    return ("K2", sorted(cells)) if cells else None


def h3d_erosion(saving_gap, saving_ctrl):
    """Erosion = 1 - saving(P10)/saving(P10c); undefined (None) if control saving <= 0 (addendum)."""
    if saving_ctrl is None or saving_ctrl <= 0:
        return None
    return 1.0 - saving_gap / saving_ctrl


def k4(erosion, p11_fail_share, p11c_pass):
    hits = []
    if erosion is not None and erosion >= 0.50:
        hits.append("erosion")
    if p11c_pass and p11_fail_share > 0.50:
        hits.append("latent")
    return ("K4", hits) if hits else None


def k5_k6(conclusive):
    """conclusive: {cell: dict(cpca_c1, cpca_best_replay, cpca_best_policy, replay_eligible)} for conclusive
    primary cells only. Both rules require >=1 conclusive cell and an eligible replay policy (addendum 4)."""
    if not conclusive or not all(v["replay_eligible"] for v in conclusive.values()):
        return []
    out = []
    if all(1 - v["cpca_c1"] / v["cpca_best_replay"] < 0.05 for v in conclusive.values()):
        out.append(("K5", sorted(conclusive)))
    if all(v["cpca_best_replay"] <= 1.05 * v["cpca_best_policy"] for v in conclusive.values()):
        out.append(("K6", sorted(conclusive)))
    return out
