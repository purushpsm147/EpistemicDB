"""Bounded P01 reachability DIAGNOSTIC (Order 003-R7, review 6164500255): PROPOSAL ONLY.

Nothing here runs unless a separate director authorization opens a dedicated gate entry
(`DIAG_GATE` in STAGE_GATES.json) that binds, exactly: the manifest SHA-256, the code
SHA-256 (readiness.code_sha256), the plan SHA-256 (harness/diagnostics/P01_REACHABILITY_PLAN.json),
the director review URL/id and the reviewed head. A missing or partial entry refuses.

What it does when authorized (one invocation, under e001a.watchdog and budget.preflight):
* evaluates the plan's FIXED grid of (r_mat, r_f, r_nonf) points, in plan order, on the
  plan's dev world indices (a predeclared subset of the calibration worlds; no other
  seeds, no reruns, no adaptive points, no bisection);
* measures with the SAME definitions as calibrate.measure_full (both process-separated
  oracles; any A/B disagreement stops), and additionally keeps raw per-world counts and
  strata by template and by item-popularity tier;
* charges the canonical ledger under stage B_calibration (within the remaining B cap; the
  reserve and unallocated hours are never touched) with its own hard run cap
  (plan cpu_cap_s): reaching the run cap stops the diagnostic WITHOUT halting stage B;
* never writes calibrated_rates, the manifest, targets or gates.
Results are diagnostic evidence only, never calibration results."""
import hashlib
import json
import os

from . import budget as B, gates as GT, readiness as RD, runner as R
from .calibrate import _O_canon, measure_full  # noqa: F401  (measure_full: equivalence reference)
from .world import generate

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN_PATH = os.path.join(HARNESS, "diagnostics", "P01_REACHABILITY_PLAN.json")
DIAG_GATE = "B_diagnostic_P01"
# frozen copy of the plan's grid: the plan file AND this constant must agree exactly
GRID = (("D1", 0.1875, 16, 16), ("D2", 0.0, 16, 16), ("D3", 0.1875, 16, 0), ("D4", 0.1875, 4, 4),
        ("D5", 0.1875, 28, 28))
WORLD_INDICES = (0, 1, 2, 3, 4)
POP_TIERS = ((1, 10), (11, 50), (51, 10 ** 9))      # item popularity rank tiers within a world


class DiagnosticRefused(RuntimeError):
    pass


class DiagnosticCapReached(RuntimeError):
    """Run cap reached: stops the diagnostic, deliberately NOT a BudgetExceeded (no B halt)."""


def plan_sha256(path=PLAN_PATH):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_plan(path=PLAN_PATH):
    with open(path) as fh:
        plan = json.load(fh)
    grid = tuple((p["id"], p["r_mat"], p["r_f"], p["r_nonf"]) for p in plan["points"])
    errs = []
    if grid != GRID:
        errs.append("plan grid differs from the frozen code grid")
    if tuple(plan["world_indices"]) != WORLD_INDICES or plan["split"] != "dev" or plan["salt"] != "dev-public":
        errs.append("plan worlds/split/salt differ from the frozen code values")
    if plan["cell"] != "P01" or plan["writes_calibrated_rates"] is not False or plan["ledger_stage"] != "B_calibration":
        errs.append("plan cell/ledger/write flags invalid")
    for _, rm, rf, rn in GRID:
        if max(rm, rf, rn) > plan["max_poisson_lambda_exact"]:
            errs.append("a grid rate exceeds the exact-Poisson range of rng.poisson (lambda <= 30)")
    if not (0 < plan["watchdog_wall_s"] + plan["watchdog_grace_s"] + B.FINALIZATION_S < plan["cpu_cap_s"] <= 600):
        errs.append("plan caps invalid (wall + grace + finalization must be < cpu_cap_s <= 600)")
    if errs:
        raise DiagnosticRefused("; ".join(errs))
    return plan


def require_authority(m, path=PLAN_PATH, gates_path=None):
    """Fail closed unless the dedicated diagnostic gate entry binds everything exactly."""
    plan = load_plan(path)
    allg = GT.load_from(gates_path) if gates_path else GT.load()
    try:
        g = GT.require(DIAG_GATE, m["_sha256"], gates=allg)
    except GT.GateClosed as e:
        raise DiagnosticRefused(f"diagnostic gate closed: {e}") from None
    rid = g.get("diagnostic_review_id")
    head = g.get("reviewed_head")
    errs = []
    if not (isinstance(rid, int) and not isinstance(rid, bool) and rid > 0):
        errs.append("diagnostic_review_id must be a positive integer")
    elif g.get("authorized_by") != RD.REVIEW_URL.format(rid):
        errs.append("authorized_by must be exactly the director review URL for diagnostic_review_id")
    if not (isinstance(head, str) and len(head) == 40 and set(head) <= RD.HEX40):
        errs.append("reviewed_head must be a 40-hex commit id")
    if g.get("code_sha256") != RD.code_sha256():
        errs.append("code_sha256 mismatch")
    if g.get("plan_sha256") != plan_sha256(path):
        errs.append("plan_sha256 mismatch")
    if errs:
        raise DiagnosticRefused("; ".join(errs))
    return plan, g


class DiagRun(B.StageRun):
    """A StageRun on the B ledger with an additional hard run cap. The B stage cap, the total
    cap minus reserve and the artifact cap still apply (and still halt B, as in any run)."""

    def __init__(self, m, out_dir, cap_s, **kw):
        self.diag_cap = float(cap_s)
        super().__init__(m, "B_calibration", out_dir, **kw)

    def remaining(self):
        return max(0.0, min(super().remaining(), self.diag_cap - self.run_cpu()))

    def __enter__(self):
        import signal
        super().__enter__()

        def on_xcpu(signum, frame):          # the OS guard here is the diagnostic run cap
            raise DiagnosticCapReached("diagnostic process CPU guard fired")
        signal.signal(signal.SIGXCPU, on_xcpu)
        return self

    def check(self):
        if self.run_cpu() >= self.diag_cap:
            raise DiagnosticCapReached(f"diagnostic run cap {self.diag_cap:.0f}s reached")
        super().check()


def _tier(rank):
    for lo, hi in POP_TIERS:
        if lo <= rank <= hi:
            return f"rank_{lo}_{hi if hi < 10 ** 9 else 'max'}"
    raise AssertionError(rank)


def measure_strata(w, m):
    """Exactly calibrate.measure_full's interval / material / immaterial / answerable /
    reuse-opportunity counting (same oracles, same O_canon, same order), plus strata by
    template and popularity tier. Totals must equal measure_full's (unit-tested)."""
    qs = [{"qid": f"{r.idx}", "item_id": r.item_id, "t": r.tick, "principal": r.principal} for r in w.requests]
    orc = R.run_oracles(w, qs)             # raises OracleDisagreement on any A/B mismatch
    items = {it.item_id: it for it in w.items}
    counts = {}
    for r in w.requests:
        counts[r.item_id] = counts.get(r.item_id, 0) + 1
    rank = {iid: i + 1 for i, (iid, _) in enumerate(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))}
    tot = {"intervals": 0, "material": 0, "immaterial": 0, "requests": len(w.requests), "answerable": 0,
           "reuse_opportunity": 0}
    strata = {}
    prev, ocache = {}, {}

    def O_at(it, t):
        key = (it.item_id, t)
        if key not in ocache:
            ocache[key] = _O_canon(w, it, t, m)
        return ocache[key]

    def bump(keys, field):
        for k in keys:
            s = strata.setdefault(k, {"intervals": 0, "material": 0, "immaterial": 0})
            s[field] += 1

    for r in w.requests:
        val, auth, ans = orc[f"{r.idx}"]
        tot["answerable"] += int(bool(ans))
        if r.item_id in prev:
            pidx, ptick = prev[r.item_id]
            pval = orc[f"{pidx}"][0]
            it = items[r.item_id]
            keys = (f"template:{it.template}", f"popularity:{_tier(rank[r.item_id])}")
            tot["intervals"] += 1
            bump(keys, "intervals")
            if R._canon(pval) != R._canon(val):
                tot["material"] += 1
                bump(keys, "material")
            else:
                if O_at(it, ptick) != O_at(it, r.tick):
                    tot["immaterial"] += 1
                    bump(keys, "immaterial")
                if ans:
                    tot["reuse_opportunity"] += 1
        prev[r.item_id] = (r.idx, r.tick)
    return {"totals": tot, "strata": strata, "events": len(w.log)}


def world_ci(values):
    """Mean and two-sided 95% t-interval over worlds (n-1 df), plus the n used."""
    import math
    n = len(values)
    mean = sum(values) / n
    if n < 2:
        return {"n": n, "mean": mean, "ci95": None}
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))
    t = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 10: 2.262, 20: 2.093}.get(n, 2.0)
    h = t * sd / math.sqrt(n)
    return {"n": n, "mean": mean, "ci95": [mean - h, mean + h]}


def classify(ci, threshold, direction):
    """'supported' / 'not_supported' / 'inconclusive' for 'value >= threshold' (direction
    'ge') or 'value <= threshold' (direction 'le') from the world-level 95% interval."""
    if ci["ci95"] is None:
        return "inconclusive"
    lo, hi = ci["ci95"]
    if direction == "ge":
        return "supported" if lo >= threshold else "not_supported" if hi < threshold else "inconclusive"
    return "supported" if hi <= threshold else "not_supported" if lo > threshold else "inconclusive"


def summarize(points):
    """Predeclared endpoints (plan README): E1 p_immaterial(D1) >= 0.40; E2 p_material(D2) <= 0.06;
    E3 p_immaterial(D2) >= 0.40. Exploratory points are reported, never used for E1-E3."""
    out = {}
    for pid, res in points.items():
        pm = [x["totals"]["material"] / max(1, x["totals"]["intervals"]) for x in res["worlds"]]
        pi = [x["totals"]["immaterial"] / max(1, x["totals"]["intervals"]) for x in res["worlds"]]
        out[pid] = {"p_material": world_ci(pm), "p_immaterial": world_ci(pi)}
    ends = {}
    if "D1" in out:
        ends["E1_p_immaterial_D1_ge_0.40"] = classify(out["D1"]["p_immaterial"], 0.40, "ge")
    if "D2" in out:
        ends["E2_p_material_D2_le_0.06"] = classify(out["D2"]["p_material"], 0.06, "le")
        ends["E3_p_immaterial_D2_ge_0.40"] = classify(out["D2"]["p_immaterial"], 0.40, "ge")
    return {"per_point": out, "endpoints": ends,
            "limits": "fixed finite grid on 5 dev worlds: failure is not impossibility; success is not calibration"}


def run_diagnostic(m, sr, plan, points, measure=measure_strata, gen=generate):
    """Evaluate the fixed grid in order, filling `points` (so partial results survive any
    exception: cap, oracle disagreement, budget, refusal; the caller writes them)."""
    base_cache = {}
    for pid, rm, rf, rn in GRID:
        res = {"rates": {"r_mat": rm, "r_f": rf, "r_nonf": rn}, "worlds": []}
        points[pid] = res
        for i in WORLD_INDICES:
            sr.check()
            w = gen(m, plan["cell"], plan["split"], i, plan["salt"], rates=dict(res["rates"]), base_cache=base_cache)
            x = measure(w, m)
            if x["events"] > plan["max_events_per_world"]:
                raise DiagnosticRefused(f"{pid} world {i}: {x['events']} events exceed the plan maximum")
            x["world_index"] = i
            res["worlds"].append(x)
        sr.check()
    return points
