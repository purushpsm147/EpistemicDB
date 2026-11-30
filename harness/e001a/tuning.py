"""Development tuning and the tuning-freeze artifact (protocol §7.4, §10.2, §10.4 +
addendum 4). Pure functions over development aggregates; no held-out data.

dev[(pid, cfg_index)] = list of 20 per-world aggregates (runner.world_summary values).
"""
import hashlib
import json

from . import analysis as A

BASELINES = ("B0", "B0f", "B1", "B1a", "B2", "B3", "B4L", "B5", "B6")


def _best(dev, pid, ok):
    cands = [(A.cpca(v), ci) for (p, ci), v in dev.items() if p == pid and ok(v) and A.cpca(v) is not None]
    return min(cands)[1] if cands else None


def freeze(cell_id, dev, resamples=2000, seed=7):
    b0f = dev[("B0f", 0)]
    util_ok = lambda v: A.matched_utility(v, b0f, resamples, seed)
    common = lambda v: A.common_screen(v)[0] and util_ok(v)
    s2sel = lambda v: A.s2_dev_filter(v) and util_ok(v)
    chosen = {}
    for pid in BASELINES:
        ci = _best(dev, pid, common)
        if ci is not None:
            chosen[pid] = ci
    ystar = min(((A.cpca(dev[(p, ci)]), p, ci) for p, ci in chosen.items()), default=None)
    # S2 family (addendum 4): tunable baselines configured with the S2 dev filter
    s2_base = {}
    for pid in BASELINES:
        ci = _best(dev, pid, s2sel)
        if ci is not None:
            s2_base[pid] = ci
    s2_comp = min(((A.cpca(dev[(p, ci)]), p, ci) for p, ci in s2_base.items()), default=None)
    s2_cand = min(((A.cpca(dev[(p, 0)]), p) for p in ("C2", "C3") if (p, 0) in dev and s2sel(dev[(p, 0)])),
                  default=None)
    out = {"cell": cell_id,
           "comparator": None if ystar is None else {"policy": ystar[1], "config_index": ystar[2]},
           "baseline_configs": chosen,
           "s2_comparator": None if s2_comp is None else {"policy": s2_comp[1], "config_index": s2_comp[2]},
           "s2_candidate": None if s2_cand is None else s2_cand[1],
           "k2_evaluable": s2_comp is not None and s2_cand is not None}
    out["sha256"] = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()
    return out
