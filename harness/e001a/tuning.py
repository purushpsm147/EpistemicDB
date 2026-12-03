"""Development tuning and the tuning-freeze artifact (protocol §7.4, §10.2, §10.4 +
addendum 4). Pure functions over development aggregates; no held-out data.

dev[(pid, cfg_index)] = {world_index: aggregate} for the 20 development worlds
(runner.world_summary values). Every configuration must cover exactly the same 20
world indices, so all contrasts are paired by world.

Bootstrap settings come from the manifest (`analysis.bootstrap.resamples` and
`utility.bootstrap_resamples`, both 10,000).
A configuration with zero correct-authorized answers has undefined CPCA and is recorded
as ineligible with that reason; a zero-denominator bootstrap replicate in a utility check
is recorded as an explicit analysis blocker for that configuration (never discarded
silently). Missing or unpaired development worlds, or an undefined B0f reference, raise
AnalysisBlocker and no freeze is produced.
"""
import hashlib
import json

from . import analysis as A

BASELINES = ("B0", "B0f", "B1", "B1a", "B2", "B3", "B4L", "B5", "B6")


def _paired(dev, n_worlds):
    keys = None
    out = {}
    for k, v in dev.items():
        if not isinstance(v, dict):
            raise A.AnalysisBlocker(f"{k}: development aggregates must be keyed by world index")
        ks = sorted(v)
        if len(ks) != n_worlds:
            raise A.AnalysisBlocker(f"{k}: {len(ks)} development worlds, exactly {n_worlds} required")
        if keys is None:
            keys = ks
        elif ks != keys:
            raise A.AnalysisBlocker(f"{k}: development worlds are not paired with the other configurations")
        out[k] = [v[i] for i in keys]
    return out, keys


def freeze(cell_id, dev, m, seed=7):
    an = m["analysis"]
    resamples = an["bootstrap"]["resamples"]
    if m["utility"]["bootstrap_resamples"] != resamples:
        raise A.AnalysisBlocker("manifest analysis/utility bootstrap resample counts disagree")
    n_worlds = m["calibration"]["worlds"]
    seq, world_ids = _paired(dev, n_worlds)
    if ("B0f", 0) not in seq:
        raise A.AnalysisBlocker("B0f development aggregates missing (utility reference)")
    b0f = seq[("B0f", 0)]
    if A.cpca(b0f) is None:
        raise A.AnalysisBlocker("B0f has zero correct-authorized answers on development worlds")
    status = {}

    def util_ok(key, v):
        try:
            return A.matched_utility(v, b0f, resamples, seed)
        except A.AnalysisBlocker as e:
            status[key] = f"analysis_blocker: {e}"
            return False

    def eligible(key, screen):
        v = seq[key]
        if A.cpca(v) is None:
            status[key] = "ineligible: zero correct-authorized answers (CPCA undefined)"
            return False
        if not screen(v):
            status.setdefault(key, "fails_screen")
            return False
        if not util_ok(key, v):
            status.setdefault(key, "fails_matched_utility_vs_B0f")
            return False
        status.setdefault(key, "eligible")
        return True

    def best(pid, screen):
        c = [(A.cpca(seq[k]), k[1]) for k in seq if k[0] == pid and eligible(k, screen)]
        return min(c)[1] if c else None

    common = lambda v: A.common_screen(v)[0]
    chosen = {p: ci for p in BASELINES for ci in [best(p, common)] if ci is not None}
    ystar = min(((A.cpca(seq[(p, ci)]), p, ci) for p, ci in chosen.items()), default=None)
    common_status = dict(status)
    status.clear()
    # S2 family (addendum 4): tunable baselines configured with the S2 dev filter
    s2_base = {p: ci for p in BASELINES for ci in [best(p, A.s2_dev_filter)] if ci is not None}
    s2_comp = min(((A.cpca(seq[(p, ci)]), p, ci) for p, ci in s2_base.items()), default=None)
    s2_cand = min(((A.cpca(seq[(p, 0)]), p) for p in ("C2", "C3")
                   if (p, 0) in seq and eligible((p, 0), A.s2_dev_filter)), default=None)
    out = {"cell": cell_id, "manifest_sha256": m.get("_sha256"), "bootstrap_resamples": resamples,
           "dev_world_indices": world_ids,
           "comparator": None if ystar is None else {"policy": ystar[1], "config_index": ystar[2]},
           "baseline_configs": chosen,
           "s2_comparator": None if s2_comp is None else {"policy": s2_comp[1], "config_index": s2_comp[2]},
           "s2_candidate": None if s2_cand is None else s2_cand[1],
           "k2_evaluable": s2_comp is not None and s2_cand is not None,
           "config_status_common": {f"{k[0]}#{k[1]}": v for k, v in sorted(common_status.items())},
           "config_status_s2": {f"{k[0]}#{k[1]}": v for k, v in sorted(status.items())}}
    out["sha256"] = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()
    return out
