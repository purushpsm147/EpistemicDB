"""Resource budget enforcement (protocol §12 + manifest `budget`, addendum 5).

* Per-stage cumulative CPU caps, including child processes (oracle evaluators), kept in
  a ledger file next to the run artifacts so the cap holds across invocations.
* No borrowing: each stage has only its own cap. The 0.5 h reserve is not drawn
  automatically; it needs an explicit director-authorised re-run (not implemented here).
* Pilot projection: Stage A measures per-evaluation policy, memoized-oracle and
  authorization-check CPU separately; stages B, C and D+E are refused when their
  worst-case projection exceeds their cap; F is cut to >= 100 points, else dropped.
* Hard artifact cap (compressed bytes, all stages together), deterministic gzip
  (mtime = 0, no file name) and incomplete-artifact labelling when a cap halts a stage.
"""
import gzip
import io
import json
import os
import resource

STAGE_BUDGET_KEY = {"A_pilot_smoke": "A_pilot_smoke", "B_calibration": "B_calibration",
                    "C_dev_tuning": "C_dev_tuning", "D_heldout": "DE_heldout_and_oracle", "F_sweep": "F_sweep"}

# Authorization checks actually executed (review 6116095070 item 4): runner.build_queries
# issues up to 4 per request (2 attempt-serve ticks + use tick + terminal abstention tick),
# x 2 evaluators. §12.1a assumed 2 per request; the projection uses the actual 4.
AUTH_PER_REQUEST = 4
AUTH_CHECKS = {"C_dev_tuning": 14 * 20 * 1000 * 29 * AUTH_PER_REQUEST * 2,
               "D_heldout": 14 * 60 * 1000 * 15 * AUTH_PER_REQUEST * 2,
               "F_sweep": 200 * 6 * 1000 * 29 * AUTH_PER_REQUEST * 2}
# Each oracle query also evaluates observed partitions at its origin tick (memoized per
# (item, tick)); worst case doubles the memoized value/domain evaluations.
ORACLE_ORIGIN_FACTOR = 2
# Calibration: 24 bisection iterations + 1 joint re-check + up to 7 q_auth floor steps
# (P12: 0.60 -> 0.95), per cell over 20 worlds, 1,000 requests, 2 evaluators; plus an
# O re-derivation at both ends of each reuse interval.
B_RUNS_PER_CELL = 24 + 1 + 7
B_ORACLE = 14 * 20 * B_RUNS_PER_CELL * 1000 * 2
B_AUTH = B_ORACLE
B_DERIVE = 14 * 20 * B_RUNS_PER_CELL * 1000 * 2


class BudgetExceeded(RuntimeError):
    pass


class ArtifactCapExceeded(BudgetExceeded):
    pass


class ProjectionRefused(RuntimeError):
    pass


def cpu_seconds():
    """Own plus waited-for children CPU (user + system)."""
    a = resource.getrusage(resource.RUSAGE_SELF)
    b = resource.getrusage(resource.RUSAGE_CHILDREN)
    return a.ru_utime + a.ru_stime + b.ru_utime + b.ru_stime


def children_cpu_seconds():
    b = resource.getrusage(resource.RUSAGE_CHILDREN)
    return b.ru_utime + b.ru_stime


def self_cpu_seconds():
    a = resource.getrusage(resource.RUSAGE_SELF)
    return a.ru_utime + a.ru_stime


def gzip_bytes(data: bytes) -> bytes:
    """Deterministic gzip: fixed mtime and empty file name, so identical input gives
    identical bytes."""
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as fh:
        fh.write(data)
    return buf.getvalue()


def jsonl_bytes(records) -> bytes:
    return "".join(json.dumps(r, sort_keys=True, default=list) + "\n" for r in records).encode()


def stage_cap_seconds(m, stage):
    return m["budget"]["stages"][STAGE_BUDGET_KEY[stage]]["cpu_hours_max"] * 3600.0


def artifact_cap_bytes(m):
    return int(m["budget"]["artifacts"]["compressed_gb_max"] * 1e9)


class Ledger:
    """Persistent per-run-directory budget ledger."""

    def __init__(self, m, out_dir):
        self.m, self.path = m, os.path.join(out_dir, "budget_ledger.json")
        os.makedirs(out_dir, exist_ok=True)
        if os.path.exists(self.path):
            with open(self.path) as fh:
                self.d = json.load(fh)
            if self.d.get("manifest_sha256") != m["_sha256"]:
                raise BudgetExceeded("budget ledger belongs to a different manifest; use a fresh run directory")
        else:
            self.d = {"manifest_sha256": m["_sha256"], "cpu_seconds": {}, "artifact_bytes": 0,
                      "pilot": None, "halted": {}}

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(self.d, fh, indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    def used(self, stage):
        return self.d["cpu_seconds"].get(stage, 0.0)


ACTIVE = None          # the StageRun currently executing (for subprocess CPU limits)


def dir_bytes(path):
    n = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                n += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n


def child_preexec(seconds):
    """preexec_fn for a child process: hard OS CPU limit of `seconds` (rounded up)."""
    import math

    def f():
        lim = max(1, math.ceil(seconds))
        resource.setrlimit(resource.RLIMIT_CPU, (lim, lim + 1))
    return f


def run_child(cmd, **kw):
    """subprocess.run under the active stage's remaining CPU (OS-enforced). A child killed
    for exceeding it raises BudgetExceeded (after the stage is halted and persisted)."""
    import signal
    import subprocess
    sr = ACTIVE
    if sr is not None:
        sr.check()
        kw["preexec_fn"] = child_preexec(sr.remaining())
    check = kw.pop("check", False)
    p = subprocess.run(cmd, **kw)
    if sr is not None:
        if p.returncode in (-signal.SIGXCPU, -signal.SIGKILL):
            sr._halt("child process killed at the stage CPU limit")
        sr.check()
    if check and p.returncode != 0:
        raise subprocess.CalledProcessError(p.returncode, cmd, p.stdout, p.stderr)
    return p


class StageRun:
    """Context for one invocation of a stage. Call `check()` between units of work and
    `check_next(estimate_s)` before starting a unit; both raise BudgetExceeded rather than
    letting the stage exceed its own cap. Artifacts go through `write()`."""

    def __init__(self, m, stage, out_dir):
        self.m, self.stage, self.out_dir = m, stage, out_dir
        self.led = Ledger(m, out_dir)
        if self.led.d["halted"].get(stage):
            raise BudgetExceeded(f"stage {stage} was halted at its cap; director decision required")
        self.cap = stage_cap_seconds(m, stage)
        self.t0 = cpu_seconds()
        self.base = self.led.used(stage)
        self.written = []

    def used(self):
        return self.base + (cpu_seconds() - self.t0)

    def remaining(self):
        return max(0.0, self.cap - self.used())

    # -- enforcement: units of work call check(); children get an OS CPU limit of the
    # remaining budget (run_child); this process gets a SIGXCPU guard at the remaining
    # budget, re-armed at every check. Any exception persists consumption and labels the
    # stage incomplete (context manager).
    def __enter__(self):
        import signal
        global ACTIVE
        ACTIVE = self
        self._old_rl = resource.getrlimit(resource.RLIMIT_CPU)

        def on_xcpu(signum, frame):
            raise BudgetExceeded(f"stage {self.stage}: process CPU guard fired")
        self._old_handler = signal.signal(signal.SIGXCPU, on_xcpu)
        self._arm()
        return self

    def _arm(self):
        import math
        soft = math.ceil(self_cpu_seconds() + self.remaining()) + 1
        hard = self._old_rl[1]
        if hard != resource.RLIM_INFINITY:
            soft = min(soft, hard)
        resource.setrlimit(resource.RLIMIT_CPU, (soft, hard))

    def __exit__(self, et, ev, tb):
        import signal
        global ACTIVE
        resource.setrlimit(resource.RLIMIT_CPU, self._old_rl)
        signal.signal(signal.SIGXCPU, self._old_handler)
        ACTIVE = None
        if et is not None:
            if not self.led.d["halted"].get(self.stage):
                why = f"{et.__name__}: {ev}"
                self.led.d["cpu_seconds"][self.stage] = self.used()
                if issubclass(et, BudgetExceeded):
                    self.led.d["halted"][self.stage] = why
                self.led.save()
                self.mark_incomplete(why)
        return False

    def _halt(self, why, exc=BudgetExceeded):
        self.led.d["cpu_seconds"][self.stage] = self.used()
        self.led.d["halted"][self.stage] = why
        self.led.save()
        self.mark_incomplete(why)
        raise exc(f"stage {self.stage} halted: {why}")

    def check(self):
        if self.used() >= self.cap:
            self._halt(f"cpu cap {self.cap:.0f}s reached")
        if ACTIVE is self:
            self._arm()

    def check_next(self, estimate_s):
        if self.used() + estimate_s > self.cap:
            self._halt(f"next unit (est. {estimate_s:.1f}s) would exceed cpu cap {self.cap:.0f}s")

    def write(self, path, data: bytes):
        """Every file a stage writes (artifacts, summaries, timing metadata) goes through
        here. The cap is checked against ALL bytes in the run directory (ledger and markers
        included), not a running counter."""
        cap = artifact_cap_bytes(self.m)
        prev = os.path.getsize(path) if os.path.exists(path) else 0
        if dir_bytes(self.out_dir) - prev + len(data) > cap:
            self._halt(f"artifact cap {cap} bytes would be exceeded", ArtifactCapExceeded)
        with open(path, "wb") as fh:
            fh.write(data)
        self.led.d["artifact_bytes"] = dir_bytes(self.out_dir)
        self.written.append(path)

    def mark_incomplete(self, why):
        with open(os.path.join(self.out_dir, f"{self.stage}.INCOMPLETE.json"), "w") as fh:
            json.dump({"stage": self.stage, "complete": False, "reason": why, "artifacts": self.written},
                      fh, indent=1, sort_keys=True)

    def close(self):
        used = self.used()
        self.led.d["cpu_seconds"][self.stage] = used
        self.led.save()
        return used


# ---------------------------------------------------------------- pilot projection
def unit_costs(policy_cpu, policy_evals, oracle_stats, oracle_children_cpu):
    """Per-evaluation CPU seconds from the Stage A pilot.

    policy:  policy CPU / policy-request evaluations.
    oracle:  (children CPU minus authorization CPU) / memoized value evaluations, summed
             over both evaluators. Including process start-up and unpickling makes it
             conservative.
    auth:    authorization CPU / authorization checks, summed over both evaluators."""
    n_val = sum(s["n_value"] for s in oracle_stats.values())
    n_auth = sum(s["n_auth"] for s in oracle_stats.values())
    cpu_auth = sum(s["cpu_auth"] for s in oracle_stats.values())
    return {"policy_s": policy_cpu / max(1, policy_evals),
            "oracle_s": max(0.0, oracle_children_cpu - cpu_auth) / max(1, n_val),
            "auth_s": cpu_auth / max(1, n_auth),
            "n_policy_evals": policy_evals, "n_oracle_values": n_val, "n_auth_checks": n_auth}


def project(m, u):
    """Worst-case projection per stage from manifest `budget.evaluations_worst_case` and
    §12.1a. Returns {stage: {projected_s, cap_s, decision, ...}}."""
    ev = m["budget"]["evaluations_worst_case"]
    # §12.1a's 2-per-request total, kept as a cross-check of the formulas above
    assert abs(sum(AUTH_CHECKS.values()) / 2 - ev["auth_checks_total"]) / ev["auth_checks_total"] < 0.01
    f = ORACLE_ORIGIN_FACTOR
    s = {
        "B_calibration": B_ORACLE * f * u["oracle_s"] + B_AUTH * u["auth_s"] + B_DERIVE * u["policy_s"],
        "C_dev_tuning": ev["C_policy"] * u["policy_s"] + ev["C_oracle"] * f * u["oracle_s"]
                        + AUTH_CHECKS["C_dev_tuning"] * u["auth_s"],
        "D_heldout": ev["D"] * u["policy_s"] + ev["E_oracle"] * f * u["oracle_s"] + AUTH_CHECKS["D_heldout"] * u["auth_s"],
        "F_sweep": ev["F_policy"] * u["policy_s"] + ev["F_oracle"] * f * u["oracle_s"]
                   + AUTH_CHECKS["F_sweep"] * u["auth_s"],
    }
    out = {}
    for st, proj in s.items():
        cap = stage_cap_seconds(m, st)
        if st != "F_sweep":
            dec = "ok" if proj <= cap else "stop_before_stage_director_decision"
            out[st] = {"projected_s": proj, "cap_s": cap, "decision": dec}
        else:
            pts = m["sweep"]["points"] if "sweep" in m and "points" in m["sweep"] else 200
            if proj <= cap:
                out[st] = {"projected_s": proj, "cap_s": cap, "decision": "ok", "points": pts}
            else:
                keep = int(pts * cap / proj)
                mn = m["sweep"].get("min_points_if_budget_cut", 100) if "sweep" in m else 100
                out[st] = {"projected_s": proj, "cap_s": cap, "points": keep if keep >= mn else 0,
                           "decision": f"reduce_points_to_{keep}" if keep >= mn else "drop_F_and_report"}
    return out


def require_projection(m, stage, out_dir):
    """Refuse B, C or D+E unless the Stage A pilot projection exists and is within cap."""
    led = Ledger(m, out_dir)
    pj = (led.d.get("pilot") or {}).get("projection")
    if not pj:
        raise ProjectionRefused("no Stage A pilot projection in this run directory; run Stage A first")
    p = pj[stage]
    if not p["decision"].startswith(("ok", "reduce_points")):
        raise ProjectionRefused(f"{stage} projected {p['projected_s']:.0f}s over cap {p['cap_s']:.0f}s: "
                                "stop and request a director decision")
    return p
