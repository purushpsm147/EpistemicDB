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


HARNESS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER_PATH = os.path.join(HARNESS_DIR, "BUDGET_LEDGER.json")
RESERVE_CPU_S = 0.5 * 3600            # manifest reserve: one re-run of a failed dev stage, never auto-drawn
RESERVE_ARTIFACT_BYTES = 50_000_000   # headroom kept free for ledger, markers and finalization metadata
RESERVE_TEMP_BYTES = 1_000_000_000    # free disk required for temporary oracle files and checkpoints
FINALIZATION_S = 30.0                 # CPU allowance for shutdown, final writes and ledger finalization


class PreflightFailed(RuntimeError):
    pass


class LedgerBusy(RuntimeError):
    pass


def _acquire(path, timeout):
    import fcntl
    import time
    fh = open(path + ".lock", "a")
    t_end = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            if time.monotonic() >= t_end:
                fh.close()
                raise LedgerBusy(f"budget ledger {path} is locked by another execution") from None
            time.sleep(0.05)


class ledger_lock:
    """Exclusive inter-process lock on a ledger (`<ledger>.lock`, flock). Every
    authoritative read-modify-write of the ledger happens while holding it: StageRun holds
    it for the whole execution; standalone mutations (charge_external, amendment migration)
    take it, re-read the file and then write. timeout=0 means non-blocking."""

    def __init__(self, path, timeout=30.0):
        self.path, self.timeout, self.fh = path, timeout, None

    def __enter__(self):
        self.fh = _acquire(self.path, self.timeout)
        return self

    def __exit__(self, *a):
        self.fh.close()
        return False


class Ledger:
    """The single persistent budget ledger (Order 003-R item 3), committed in the repository
    at harness/BUDGET_LEDGER.json. It is cumulative across invocations, run directories and
    stages; a fresh run directory never resets it. It is never created implicitly: a missing
    or unreadable ledger, or one for a different manifest, fails closed (`bootstrap` exists
    for tests and for a director-authorized new ledger only).

    entries: one per execution, {run_id, stage, cpu_internal, cpu_external, charged, bytes,
    ref}; charged = max(internal, external). Stage usage is the sum of charged CPU, and the
    artifact total is the sum of bytes over all executions."""

    def __init__(self, m, path=None):
        self.m, self.path = m, path or LEDGER_PATH
        self.reload()

    def reload(self):
        """(Re-)read the authoritative state from disk; callers mutating the ledger do this
        while holding ledger_lock, so no stale in-memory state is ever written back."""
        m = self.m
        try:
            with open(self.path) as fh:
                self.d = json.load(fh)
        except (OSError, ValueError) as e:
            raise BudgetExceeded(f"budget ledger {self.path} missing or unreadable ({e}); fail closed") from None
        if self.d.get("manifest_sha256") != m["_sha256"]:
            raise BudgetExceeded("budget ledger belongs to a different manifest; fail closed")

    @staticmethod
    def bootstrap(path, m, entries=()):
        if os.path.exists(path):
            raise BudgetExceeded(f"refusing to overwrite existing ledger {path} (no reset or rebind)")
        d = {"manifest_sha256": m["_sha256"], "entries": list(entries), "halted": {}, "pilot": None,
             "reserve": {"cpu_s": RESERVE_CPU_S, "artifact_bytes": RESERVE_ARTIFACT_BYTES, "auto_borrow": False}}
        with open(path, "w") as fh:
            json.dump(d, fh, indent=1, sort_keys=True)
        return path

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(self.d, fh, indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    def used(self, stage):
        return sum(e["charged"] for e in self.d["entries"] if e["stage"] == stage)

    def total_used(self):
        return sum(e["charged"] for e in self.d["entries"])

    def artifact_bytes(self):
        return sum(e.get("bytes", 0) for e in self.d["entries"])

    def entry(self, run_id):
        return next((e for e in self.d["entries"] if e["run_id"] == run_id), None)

    def record(self, run_id, stage, cpu_internal=0.0, nbytes=0, ref=""):
        e = self.entry(run_id)
        if e is None:
            e = {"run_id": run_id, "stage": stage, "cpu_internal": 0.0, "cpu_external": None, "charged": 0.0,
                 "bytes": 0, "ref": ref}
            self.d["entries"].append(e)
        e["cpu_internal"] = max(e["cpu_internal"], cpu_internal)
        e["bytes"] = max(e["bytes"], nbytes)
        e["charged"] = max(e["cpu_internal"], e["cpu_external"] or 0.0)
        return e

    def charge_external(self, run_id, cpu_external, ref="", timeout=30.0):
        """External measurement (e.g. watchdog RUSAGE_CHILDREN): the HIGHER of the internal
        and external values is charged, never the smaller. Serialized: takes the ledger lock,
        re-reads fresh state, mutates, writes; concurrent charges are never lost."""
        with ledger_lock(self.path, timeout):
            self.reload()
            e = self.entry(run_id)
            if e is None:
                raise KeyError(f"no ledger entry for run {run_id}")
            e["cpu_external"] = max(e["cpu_external"] or 0.0, cpu_external)
            e["charged"] = max(e["cpu_internal"], e["cpu_external"])
            if ref:
                e["ref"] = (e.get("ref", "") + " " + ref).strip()
            self.save()
            return dict(e)


SUCCESS_OUTCOME = "ok"


def trajectory(led, stage, cells_total, cap_s, planning_target_s=None, current_run_id=None):
    """Budget trajectory at a cell boundary (Order 003-R4; corrected under Order 003-R5).
    ADVISORY ONLY: never a stop criterion; the hard cap is enforced separately by StageRun.

    * attempts: EVERY ledger entry of the stage (successful, failed, aborted/halted,
      duplicate, legacy entries without an outcome, and the current run);
    * unique successful cells: distinct `cell` ids among entries whose `outcome` is
      SUCCESS_OUTCOME; a failed, aborted, outcome-less or repeated attempt never counts as a
      completed cell;
    * used_s: ALL charged CPU of the stage (failed and duplicate attempts included);
    * mean per unique successful cell = used_s / unique successes (wasted attempts are
      therefore carried into the projection, conservatively);
    * an entry without its external (watchdog) charge is PROVISIONAL: its charge is the
      internal estimate only and must be reconciled (charge-external) before the next cell,
      which StageRun(require_reconciled_runs=True) enforces under the ledger lock."""
    entries = [e for e in led.d["entries"] if e["stage"] == stage]
    used = sum(e["charged"] for e in entries)
    ok_cells, seen, dup, failed = [], set(), [], []
    for e in entries:
        if e.get("outcome") == SUCCESS_OUTCOME and e.get("cell") is not None:
            if e["cell"] in seen:
                dup.append(e["run_id"])
            else:
                seen.add(e["cell"])
                ok_cells.append(e["cell"])
        else:
            failed.append(e["run_id"])
    provisional = [e["run_id"] for e in entries if e.get("cpu_external") is None]
    provisional_s = sum(e["charged"] for e in entries if e.get("cpu_external") is None)
    n = len(ok_cells)
    mean = used / n if n else None
    proj = None if mean is None else used + mean * max(0, cells_total - n)
    return {"stage": stage, "attempts": len(entries), "unique_successful_cells": n,
            "successful_cell_ids": ok_cells, "duplicate_successful_attempts": dup,
            "failed_or_aborted_attempts": failed, "cells_total": cells_total,
            "used_s": used, "used_s_status": "provisional" if provisional else "reconciled",
            "provisional_runs": provisional, "provisional_internal_estimate_s": provisional_s,
            "current_run_id": current_run_id,
            "current_run_charge_status": ("provisional (internal estimate; external watchdog charge pending)"
                                          if current_run_id in provisional else
                                          "reconciled" if current_run_id else None),
            "reconciliation": "final external charge of every provisional run must be recorded "
                              "(charge-external) before the next cell; enforced under the ledger lock",
            "mean_per_successful_cell_s": mean, "projected_total_s": proj, "hard_cap_s": cap_s,
            "planning_target_s": planning_target_s,
            "advisory_over_planning_target": bool(planning_target_s is not None and proj is not None
                                                  and proj > planning_target_s),
            "projected_over_hard_cap": bool(proj is not None and proj > cap_s),
            "note": "advisory report; not a stop criterion"}


def require_reconciled(led):
    """Every earlier execution must carry its external (watchdog) CPU charge before the next
    invocation; otherwise the ledger might under-charge it. Fail closed."""
    missing = [e["run_id"] for e in led.d["entries"] if e.get("cpu_external") is None]
    if missing:
        raise PreflightFailed(f"unreconciled external CPU charge for runs {missing}; run charge-external first")


def preflight(stage, run_cap_s, env=None, out_dir=None):
    """Hard preflight: refuse to execute unless the external resource controls are in place.
    (1) the process is bound to exactly one logical CPU; (2) RLIMIT_FSIZE is finite and
    <= 64 MiB; (3) RLIMIT_CPU can be lowered (the in-process guard works); (4) it runs under
    e001a.watchdog (its process group, with a wall limit <= the stage's remaining CPU)."""
    env = os.environ if env is None else env
    errs = []
    try:
        aff = os.sched_getaffinity(0)
        if len(aff) != 1:
            errs.append(f"CPU affinity must be exactly one CPU, got {sorted(aff)}")
    except (AttributeError, OSError) as e:
        errs.append(f"CPU affinity unavailable: {e}")
    fs = resource.getrlimit(resource.RLIMIT_FSIZE)[0]
    if fs == resource.RLIM_INFINITY or fs > 64 * 1024 * 1024:
        errs.append(f"RLIMIT_FSIZE must be <= 64 MiB, got {fs}")
    try:
        cur = resource.getrlimit(resource.RLIMIT_CPU)
        resource.setrlimit(resource.RLIMIT_CPU, cur)
    except (ValueError, OSError) as e:
        errs.append(f"RLIMIT_CPU not settable: {e}")
    wall = env.get("E001A_WATCHDOG_WALL_S")
    wpid = env.get("E001A_WATCHDOG_PID")
    grace = env.get("E001A_WATCHDOG_GRACE_S")
    if not wall or not wpid or grace is None or not env.get("E001A_RUN_ID_FILE"):
        errs.append("not running under e001a.watchdog")
    else:
        if str(os.getppid()) != wpid or os.getsid(0) != os.getpid():
            errs.append("process is not the watchdog's direct child in its own session/process group")
        need = float(wall) + float(grace) + FINALIZATION_S
        if need > run_cap_s:
            errs.append(f"watchdog wall {wall}s + grace {grace}s + finalization {FINALIZATION_S:.0f}s "
                        f"exceeds the remaining stage budget {run_cap_s:.0f}s")
    import shutil
    import tempfile
    for where in {out_dir or HARNESS_DIR, tempfile.gettempdir()}:
        try:
            free = shutil.disk_usage(where).free
        except OSError:
            free = 0
        if free < RESERVE_TEMP_BYTES + RESERVE_ARTIFACT_BYTES:
            errs.append(f"insufficient free disk at {where} for temp/metadata reserve")
    if errs:
        raise PreflightFailed(f"{stage}: " + "; ".join(errs))
    return True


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
    """One execution of a stage against the persistent ledger. Call `check()` between units
    of work and `check_next(estimate_s)` before a unit; both halt rather than exceed:
    the stage's own cap (no borrowing), and the total cap minus the reserve. CPU is charged
    from PROCESS START (interpreter start-up included) plus all waited-for children, and is
    checkpointed into the ledger at every check, so an abrupt kill loses at most one unit.
    Artifact bytes are cumulative across all executions with metadata headroom reserved."""

    def __init__(self, m, stage, out_dir, ledger_path=None, run_id=None, require_reconciled_runs=False,
                 precheck=None):
        import time
        self.m, self.stage, self.out_dir = m, stage, out_dir
        self._in_with = False
        os.makedirs(out_dir, exist_ok=True)
        path = ledger_path or LEDGER_PATH
        # lock FIRST (non-blocking: refuse parallel runs), THEN the authoritative read
        try:
            self._lock = _acquire(path, 0)
        except LedgerBusy:
            raise BudgetExceeded("budget ledger is in use by another execution; refusing parallel run") from None
        try:
            self.led = Ledger(m, path)
            if require_reconciled_runs:
                require_reconciled(self.led)        # under the same lock as the new run
            if precheck is not None:
                precheck(self.led)                  # e.g. single-use authority (diagnostic), same lock
        except Exception:
            self._lock.close()
            raise
        if self.led.d["halted"].get(stage):
            self._lock.close()
            raise BudgetExceeded(f"stage {stage} was halted at its cap; director decision required")
        self.cap = stage_cap_seconds(m, stage)
        self.total_cap = m["budget"]["cpu_hours_total_max"] * 3600.0 - RESERVE_CPU_S
        self.run_id = run_id or f"{stage}-{time.time_ns()}-{os.getpid()}"
        if self.led.entry(self.run_id) is not None:
            self._lock.close()
            raise BudgetExceeded(f"run id {self.run_id} already charged; no resume without a decision")
        self.base = self.led.used(stage)
        self.base_total = self.led.total_used()
        self.base_bytes = self.led.artifact_bytes()
        self.bytes = 0
        self.written = []
        self.led.record(self.run_id, stage, cpu_seconds(), 0, ref=out_dir)
        self.led.save()
        rf = os.environ.get("E001A_RUN_ID_FILE")
        if rf:                       # lets e001a.watchdog reconcile the external charge afterwards
            with open(rf, "w") as fh:
                json.dump({"run_id": self.run_id, "ledger": self.led.path, "manifest_sha256": m["_sha256"]}, fh)

    def run_cpu(self):
        return cpu_seconds()          # since process start, incl. start-up and children

    def used(self):
        return self.base + self.run_cpu()

    def remaining(self):
        return max(0.0, min(self.cap - self.used(), self.total_cap - self.base_total - self.run_cpu()))

    def _checkpoint(self):
        """Every ledger write of a run happens while the run holds the ledger lock; a write
        after release would overwrite concurrent charges with stale state, so it refuses."""
        if getattr(self, "_lock", None) is None or self._lock.closed:
            raise RuntimeError("StageRun ledger write after the lock was released (refused)")
        self.led.record(self.run_id, self.stage, self.run_cpu(), self.bytes)
        self.led.save()

    def set_outcome(self, cell, outcome):
        """Record which cell this execution worked on and how it ended (trajectory input).
        Only SUCCESS_OUTCOME counts as a completed cell."""
        e = self.led.entry(self.run_id)
        e["cell"], e["outcome"] = cell, outcome
        self._checkpoint()

    # -- enforcement: units of work call check(); children get an OS CPU limit of the
    # remaining budget (run_child); this process gets a SIGXCPU guard at the remaining
    # budget, re-armed at every check. Any exception persists consumption and labels the
    # stage incomplete (context manager).
    def __enter__(self):
        import signal
        global ACTIVE
        ACTIVE = self
        self._in_with = True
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
        if et is not None and not self.led.d["halted"].get(self.stage):
            why = f"{et.__name__}: {ev}"
            if issubclass(et, BudgetExceeded):
                self.led.d["halted"][self.stage] = why
            self.mark_incomplete(why)
            self.led.entry(self.run_id)["outcome"] = "aborted"
            self._checkpoint()
        elif et is None:
            self._checkpoint()
        self.release()                       # only after the last ledger write
        self._in_with = False
        return False

    def _halt(self, why, exc=BudgetExceeded):
        self.led.d["halted"][self.stage] = why
        self.mark_incomplete(why)
        self.led.entry(self.run_id)["outcome"] = "aborted"
        self._checkpoint()
        raise exc(f"stage {self.stage} halted: {why}")

    def check(self):
        if self.used() >= self.cap:
            self._halt(f"cpu cap {self.cap:.0f}s reached")
        if self.base_total + self.run_cpu() >= self.total_cap:
            self._halt("total cap minus reserve reached (no automatic borrowing)")
        self._checkpoint()
        if ACTIVE is self:
            self._arm()

    def check_next(self, estimate_s):
        if estimate_s > self.remaining():
            self._halt(f"next unit (est. {estimate_s:.1f}s) would exceed the remaining budget")

    def write(self, path, data: bytes):
        """Every file a stage writes goes through here. The cap is cumulative over ALL
        executions in the ledger, with RESERVE_ARTIFACT_BYTES kept free for metadata."""
        cap = artifact_cap_bytes(self.m) - RESERVE_ARTIFACT_BYTES
        prev = os.path.getsize(path) if os.path.exists(path) else 0
        if self.base_bytes + self.bytes - prev + len(data) > cap:
            self._halt(f"artifact cap (minus {RESERVE_ARTIFACT_BYTES} bytes reserve) would be exceeded",
                       ArtifactCapExceeded)
        with open(path, "wb") as fh:
            fh.write(data)
        self.bytes += len(data) - prev
        self.written.append(path)
        self._checkpoint()

    def mark_incomplete(self, why):
        p = os.path.join(self.out_dir, f"{self.stage}.INCOMPLETE.json")
        data = json.dumps({"stage": self.stage, "run_id": self.run_id, "complete": False, "reason": why,
                           "artifacts": self.written}, indent=1, sort_keys=True).encode()
        with open(p, "wb") as fh:            # inside the reserved metadata headroom
            fh.write(data)
        self.bytes += len(data)

    def release(self):
        if getattr(self, "_lock", None) is not None and not self._lock.closed:
            self._lock.close()

    def close(self):
        """Final checkpoint. Order 003-R5: INSIDE a `with` block the lock is NOT released here;
        it is held until the last write (__exit__'s final checkpoint), and __exit__ releases
        it. Outside a `with` block (no later write follows) close() checkpoints and releases."""
        self._checkpoint()
        if not self._in_with:
            self.release()
        return self.used()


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
        if st == "F_sweep" and cap == 0:
            out[st] = {"projected_s": proj, "cap_s": 0.0, "points": 0,
                       "decision": "F_dropped_by_amendment_01"}
        elif st != "F_sweep":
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


def require_projection(m, stage, ledger_path=None):
    """Refuse B, C or D+E unless the Stage A pilot projection exists and is within cap."""
    led = Ledger(m, ledger_path)
    pj = (led.d.get("pilot") or {}).get("projection")
    if not pj:
        raise ProjectionRefused("no Stage A pilot projection in this run directory; run Stage A first")
    p = pj[stage]
    if not p["decision"].startswith(("ok", "reduce_points")):
        raise ProjectionRefused(f"{stage} projected {p['projected_s']:.0f}s over cap {p['cap_s']:.0f}s: "
                                "stop and request a director decision")
    return p
