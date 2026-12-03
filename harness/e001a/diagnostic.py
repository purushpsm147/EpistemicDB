"""Bounded P01 reachability DIAGNOSTIC (Orders 003-R7/R8): PROPOSAL ONLY; exploratory
diagnostic design, not a confirmatory study and never calibration.

Nothing here runs unless a separate director authorization creates an ACTIVATION COMMIT
whose only parent is the reviewed head and whose only change is harness/STAGE_GATES.json,
opening the dedicated gate entry `DIAG_GATE` (and no other gate) with exact bindings of
the manifest, code and plan SHA-256, the director review id/URL and the reviewed head.

Guards (Order 003-R8):
1. workload: a hard event bound enforced DURING generation (World.EVENT_LIMIT, abort-only;
   no generator semantics change), plus the hard run CPU cap, the in-process SIGXCPU guard
   and the external watchdog (540 s + 5 s);
2. incomplete points (cap/refusal/oracle stop before or during a point) are marked
   incomplete with their partial raw counts; their thresholds are "not_evaluated";
3. a local cumulative artifact cap (plan artifact_cap_bytes) covering results AND failure
   metadata (bounded, reserved headroom);
4. activation preflight: exact parent/activation commit, clean tree, exclusive gates,
   single-use ledger authority checked under the ledger lock, exact watchdog wall/grace,
   one CPU, wall + grace + finalization <= cpu cap;
5. reporting: D2 (r_mat = 0) is a CONTRAST, not a proven minimum; E1-E3 are diagnostic
   thresholds; per point both the ratio of totals and the world mean, and the joint band
   status, are reported. No impossibility or amendment-eligibility inference is made here.
The run charges the canonical ledger (stage B_calibration, within the remaining B cap; the
reserve and unallocated hours are never used) and never writes calibrated_rates."""
import contextlib
import hashlib
import json
import os
import subprocess

from . import budget as B, gates as GT, readiness as RD, runner as R
from .calibrate import _O_canon
from .world import EventLimitExceeded, World, generate

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(HARNESS)
PLAN_PATH = os.path.join(HARNESS, "diagnostics", "P01_REACHABILITY_PLAN.json")
DIAG_GATE = "B_diagnostic_P01"
LABEL = "P01-diagnostic"
GRID = (("D1", 0.1875, 16, 16), ("D2", 0.0, 16, 16), ("D3", 0.1875, 16, 0), ("D4", 0.1875, 4, 4),
        ("D5", 0.1875, 28, 28))
WORLD_INDICES = (0, 1, 2, 3, 4)
POP_TIERS = ((1, 10), (11, 50), (51, 10 ** 9))
BANDS = {"p_material": (0.04, 0.06), "p_immaterial": (0.40, 0.60)}     # P01 targets ±20% (inclusive)
FAILURE_META_RESERVE = 16384           # local bytes reserved for failure metadata
GATES_REL = "harness/STAGE_GATES.json"
ALLOWED_DIRTY = {"harness/BUDGET_LEDGER.json.lock"}


class DiagnosticRefused(RuntimeError):
    pass


class DiagnosticCapReached(RuntimeError):
    """Run cap reached: stops the diagnostic, deliberately NOT a BudgetExceeded (no B halt)."""


class DiagnosticArtifactCap(RuntimeError):
    """Local artifact cap reached (not a BudgetExceeded: no B halt)."""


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
    if (plan["cell"] != "P01" or plan["writes_calibrated_rates"] is not False
            or plan["ledger_stage"] != "B_calibration" or plan["ledger_cell_label"] != LABEL):
        errs.append("plan cell/ledger/label/write flags invalid")
    if plan.get("design") != "exploratory_diagnostic":
        errs.append("plan must be labelled design: exploratory_diagnostic")
    for _, rm, rf, rn in GRID:
        if max(rm, rf, rn) > plan["max_poisson_lambda_exact"] or plan["max_poisson_lambda_exact"] > 30:
            errs.append("a grid rate exceeds the exact-Poisson range of rng.poisson (lambda <= 30)")
    if not (0 < plan["watchdog_wall_s"] + plan["watchdog_grace_s"] + B.FINALIZATION_S <= plan["cpu_cap_s"] <= 600):
        errs.append("plan caps invalid (wall + grace + finalization must be <= cpu_cap_s <= 600)")
    if not (FAILURE_META_RESERVE < plan["artifact_cap_bytes"] <= 1_000_000):
        errs.append("plan artifact cap invalid")
    if not (0 < plan["max_events_per_world"] <= 200_000):
        errs.append("plan event bound invalid")
    if errs:
        raise DiagnosticRefused("; ".join(errs))
    return plan


def _git(args, cwd=REPO_ROOT):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, check=True).stdout


def activation_check(reviewed_head, git=_git):
    """HEAD must be exactly one commit on top of the reviewed head, changing ONLY the gate
    file, with a clean working tree (the ledger lock file excepted). Fail closed."""
    try:
        parents = git(["rev-list", "--parents", "-n", "1", "HEAD"]).split()
        changed = set(git(["diff", "--name-only", "HEAD^", "HEAD"]).split())
        dirty = [ln[3:] for ln in git(["status", "--porcelain"]).splitlines() if ln.strip()]
    except (OSError, subprocess.CalledProcessError) as e:
        raise DiagnosticRefused(f"activation check: git unavailable or failed ({type(e).__name__})") from None
    errs = []
    if len(parents) != 2 or parents[1] != reviewed_head:
        errs.append("HEAD is not a single-parent activation commit on the reviewed head")
    if changed != {GATES_REL}:
        errs.append(f"activation commit must change only {GATES_REL}, changed {sorted(changed)}")
    if [p for p in dirty if p not in ALLOWED_DIRTY]:
        errs.append("working tree not clean")
    if errs:
        raise DiagnosticRefused("; ".join(errs))
    return parents[0]


def require_authority(m, path=PLAN_PATH, gates_path=None, git=_git):
    """Fail closed unless the dedicated gate entry binds everything exactly, no other gate
    is open, and HEAD is the exact activation commit on the reviewed head."""
    plan = load_plan(path)
    allg = GT.load_from(gates_path) if gates_path else GT.load()
    try:
        g = GT.require(DIAG_GATE, m["_sha256"], gates=allg)
    except GT.GateClosed as e:
        raise DiagnosticRefused(f"diagnostic gate closed: {e}") from None
    others = sorted(k for k, v in allg.items() if k != DIAG_GATE and isinstance(v, dict) and v.get("open") is not False)
    rid = g.get("diagnostic_review_id")
    head = g.get("reviewed_head")
    errs = []
    if others:
        errs.append(f"other gates are not closed: {others}")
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
    activation_check(head, git=git)
    return plan, g


def diag_preflight(plan, env=None):
    """Exact external-control check on top of budget.preflight: the watchdog wall/grace are
    exactly the plan's, the whole-tree bound fits the run cap, one CPU, watchdog child."""
    env = os.environ if env is None else env
    errs = []
    try:
        wall, grace = float(env["E001A_WATCHDOG_WALL_S"]), float(env["E001A_WATCHDOG_GRACE_S"])
        if wall != float(plan["watchdog_wall_s"]) or grace != float(plan["watchdog_grace_s"]):
            errs.append(f"watchdog wall/grace {wall}/{grace} differ from the plan")
        if wall + grace + B.FINALIZATION_S > plan["cpu_cap_s"]:
            errs.append("watchdog wall + grace + finalization exceeds the run cap")
        if str(os.getppid()) != env["E001A_WATCHDOG_PID"] or os.getsid(0) != os.getpid():
            errs.append("not the watchdog's direct child in its own session")
    except (KeyError, ValueError):
        errs.append("not running under e001a.watchdog")
    if len(os.sched_getaffinity(0)) != 1:
        errs.append("CPU affinity must be exactly one CPU")
    if errs:
        raise DiagnosticRefused("diagnostic preflight: " + "; ".join(errs))
    return True


@contextlib.contextmanager
def event_limit(n):
    old = World.EVENT_LIMIT
    World.EVENT_LIMIT = int(n)
    try:
        yield
    finally:
        World.EVENT_LIMIT = old


def single_use(authorized_by):
    def check(led):
        used = [e["run_id"] for e in led.d["entries"]
                if e.get("cell") == LABEL or e.get("authority") == authorized_by]
        if used:
            raise DiagnosticRefused(f"diagnostic authority already used by ledger runs {used} (single use)")
    return check


class DiagRun(B.StageRun):
    """A StageRun on the B ledger with a hard run cap, a local artifact cap and a single-use
    authority check (under the ledger lock, before the run's entry is created). The B stage
    cap, the total cap minus reserve and the global artifact cap still apply."""

    def __init__(self, m, out_dir, cap_s, artifact_cap, authorized_by, **kw):
        self.diag_cap, self.local_cap, self.local_bytes = float(cap_s), int(artifact_cap), 0
        super().__init__(m, "B_calibration", out_dir, precheck=single_use(authorized_by), **kw)
        e = self.led.entry(self.run_id)
        e.update(cell=LABEL, authority=authorized_by, outcome="diagnostic_started")
        self._checkpoint()

    def __enter__(self):
        import signal
        super().__enter__()

        def on_xcpu(signum, frame):
            raise DiagnosticCapReached("diagnostic process CPU guard fired")
        signal.signal(signal.SIGXCPU, on_xcpu)
        return self

    def remaining(self):
        return max(0.0, min(super().remaining(), self.diag_cap - self.run_cpu()))

    def check(self):
        if self.run_cpu() >= self.diag_cap:
            raise DiagnosticCapReached(f"diagnostic run cap {self.diag_cap:.0f}s reached")
        super().check()

    def write(self, path, data: bytes):
        prev = os.path.getsize(path) if os.path.exists(path) else 0
        if self.local_bytes - prev + len(data) > self.local_cap - FAILURE_META_RESERVE:
            raise DiagnosticArtifactCap(f"local artifact cap {self.local_cap} bytes (minus failure reserve) reached")
        super().write(path, data)
        self.local_bytes += len(data) - prev

    def mark_incomplete(self, why):
        p = os.path.join(self.out_dir, f"{self.stage}.INCOMPLETE.json")
        data = json.dumps({"stage": self.stage, "run_id": self.run_id, "complete": False, "diagnostic": LABEL,
                           "reason": str(why)[:2000], "artifacts": [os.path.basename(x) for x in self.written][:20]},
                          indent=1, sort_keys=True).encode()
        data = data[:FAILURE_META_RESERVE]
        prev = os.path.getsize(p) if os.path.exists(p) else 0
        with open(p, "wb") as fh:
            fh.write(data)
        self.bytes += len(data) - prev
        self.local_bytes += len(data) - prev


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
    orc = R.run_oracles(w, qs)
    items = {it.item_id: it for it in w.items}
    counts = {}
    for r in w.requests:
        counts[r.item_id] = counts.get(r.item_id, 0) + 1
    rank = {iid: i + 1 for i, (iid, _) in enumerate(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))}
    tot = {"intervals": 0, "material": 0, "immaterial": 0, "requests": len(w.requests), "answerable": 0,
           "reuse_opportunity": 0}
    strata, prev, ocache = {}, {}, {}

    def O_at(it, t):
        key = (it.item_id, t)
        if key not in ocache:
            ocache[key] = _O_canon(w, it, t, m)
        return ocache[key]

    def bump(keys, field):
        for k in keys:
            strata.setdefault(k, {"intervals": 0, "material": 0, "immaterial": 0})[field] += 1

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


T_95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776}


def world_ci(values):
    """World mean and two-sided 95% t-interval (n-1 df). n = 0 -> no estimate; n = 1 -> no interval."""
    import math
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "ci95": None}
    mean = sum(values) / n
    if n < 2:
        return {"n": n, "mean": mean, "ci95": None}
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))
    h = T_95[n] * sd / math.sqrt(n)
    return {"n": n, "mean": mean, "ci95": [mean - h, mean + h]}


def classify(ci, threshold, direction, complete=True):
    """Diagnostic threshold status: 'not_evaluated' for an incomplete point or no interval;
    otherwise 'supported' / 'not_supported' / 'inconclusive' from the world-level 95% interval."""
    if not complete or ci["ci95"] is None:
        return "not_evaluated"
    lo, hi = ci["ci95"]
    if direction == "ge":
        return "supported" if lo >= threshold else "not_supported" if hi < threshold else "inconclusive"
    return "supported" if hi <= threshold else "not_supported" if lo > threshold else "inconclusive"


def _in_band(v, key):
    lo, hi = BANDS[key]
    return None if v is None else (lo <= v <= hi)


def summarize(points):
    """Per point: completeness, raw totals, ratio of totals AND world mean/CI for both rates,
    and descriptive joint band status. Diagnostic thresholds E1-E3 use COMPLETE points only."""
    out = {}
    for pid, _, _, _ in GRID:
        res = points.get(pid)
        worlds = res["worlds"] if res else []
        complete = bool(res) and len(worlds) == len(WORLD_INDICES) and not res.get("incomplete")
        tot = {k: sum(x["totals"][k] for x in worlds) for k in ("intervals", "material", "immaterial")}
        row = {"evaluated": bool(res), "complete": complete, "worlds_done": len(worlds),
               "incomplete_reason": (res or {}).get("incomplete"), "totals": tot}
        for key, num in (("p_material", "material"), ("p_immaterial", "immaterial")):
            per = [x["totals"][num] / x["totals"]["intervals"] for x in worlds if x["totals"]["intervals"] > 0]
            ratio = tot[num] / tot["intervals"] if tot["intervals"] else None
            row[key] = {"ratio_of_totals": ratio, "world": world_ci(per)}
        row["joint_band_ratio_of_totals"] = {k: _in_band(row[k]["ratio_of_totals"], k) for k in BANDS}
        row["joint_band_world_mean"] = {k: _in_band(row[k]["world"]["mean"], k) for k in BANDS}
        out[pid] = row
    ends = {
        "E1_p_immaterial_D1_ge_0.40": classify(out["D1"]["p_immaterial"]["world"], 0.40, "ge", out["D1"]["complete"]),
        "E2_p_material_D2_le_0.06": classify(out["D2"]["p_material"]["world"], 0.06, "le", out["D2"]["complete"]),
        "E3_p_immaterial_D2_ge_0.40": classify(out["D2"]["p_immaterial"]["world"], 0.40, "ge", out["D2"]["complete"]),
    }
    return {"per_point": out, "diagnostic_thresholds": ends,
            "limits": ("exploratory diagnostic on a fixed finite grid and 5 dev worlds; D2 (r_mat=0) is a contrast, "
                       "not a proven minimum of p_material; thresholds are diagnostic only; failure is not "
                       "impossibility, success is not calibration, and no amendment eligibility follows from them")}


def run_diagnostic(m, sr, plan, points, measure=measure_strata, gen=generate):
    """Evaluate the fixed grid in order, filling `points` so partial raw counts survive any
    stop. The event bound is enforced during generation (abort-only)."""
    base_cache = {}
    for pid, rm, rf, rn in GRID:
        res = {"rates": {"r_mat": rm, "r_f": rf, "r_nonf": rn}, "worlds": [], "incomplete": "not_started"}
        points[pid] = res
        for i in WORLD_INDICES:
            res["incomplete"] = f"stopped_before_or_during_world_{i}"
            sr.check()
            try:
                with event_limit(plan["max_events_per_world"]):
                    w = gen(m, plan["cell"], plan["split"], i, plan["salt"], rates=dict(res["rates"]),
                            base_cache=base_cache)
            except EventLimitExceeded as e:
                res["incomplete"] = f"event_limit_world_{i}: {e}"
                raise DiagnosticRefused(f"{pid} world {i}: {e}") from None
            x = measure(w, m)
            x["world_index"] = i
            res["worlds"].append(x)
        res["incomplete"] = None
        sr.check()
    return points
