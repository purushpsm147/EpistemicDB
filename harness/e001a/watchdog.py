"""External process-group wall-clock watchdog (Order 003-A/003-R resource controls).

  python -m e001a.watchdog WALL_S GRACE_S REPORT.json -- cmd args...

Starts cmd in a new session/process group with E001A_WATCHDOG_WALL_S and
E001A_WATCHDOG_PID set (checked by budget.preflight). At WALL_S it sends SIGTERM to the
whole group, SIGKILL after GRACE_S, and after the command exits SIGKILLs any surviving
group member. The report records wall time, exit status, CPU of all waited-for
descendants (RUSAGE_CHILDREN), CPU affinity and RLIMIT_FSIZE. Run it under `taskset -c N`
and `ulimit -f 65536` so that the whole tree inherits one CPU and the file-size limit.
(Same logic as harness/artifacts/stageA_2026-12-01/controls/watchdog.py, used for the
Stage A run, plus the environment markers for the preflight.)"""
import json
import os
import resource
import signal
import subprocess
import sys
import time


def reconcile(runid_file, cpu):
    """If the child registered a ledger run, charge the external whole-tree CPU to it (the
    ledger keeps the higher of internal and external). Fail loudly, never silently."""
    if not os.path.exists(runid_file):
        return None
    with open(runid_file) as fh:
        info = json.load(fh)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from e001a import manifest as M, budget as B
    m = M.load(M.DEFAULT_PATH)
    if m["_sha256"] != info["manifest_sha256"]:
        raise SystemExit("manifest changed during the run; external charge not reconciled")
    e = B.Ledger(m, info["ledger"]).charge_external(info["run_id"], cpu, "external watchdog RUSAGE_CHILDREN")
    return {"run_id": info["run_id"], "charged": e["charged"]}


def main(argv):
    wall, grace, report = float(argv[0]), float(argv[1]), argv[2]
    cmd = argv[argv.index("--") + 1:]
    t0 = time.monotonic()
    runid_file = report + ".runid"
    if os.path.exists(runid_file):
        os.remove(runid_file)
    env = dict(os.environ, E001A_WATCHDOG_WALL_S=str(wall), E001A_WATCHDOG_PID=str(os.getpid()),
               E001A_WATCHDOG_GRACE_S=str(grace), E001A_RUN_ID_FILE=runid_file)
    p = subprocess.Popen(cmd, start_new_session=True, env=env)
    pgid = os.getpgid(p.pid)
    action = None
    try:
        rc = p.wait(timeout=wall)
    except subprocess.TimeoutExpired:
        action = "SIGTERM_at_wall_limit"
        os.killpg(pgid, signal.SIGTERM)
        try:
            rc = p.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            action = "SIGKILL_after_grace"
            os.killpg(pgid, signal.SIGKILL)
            rc = p.wait()
    try:
        os.killpg(pgid, signal.SIGKILL)
        stragglers = True
    except ProcessLookupError:
        stragglers = False
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    out = {"cmd": cmd, "wall_limit_s": wall, "grace_s": grace, "wall_seconds": time.monotonic() - t0,
           "returncode": rc, "watchdog_action": action, "group_members_killed_after_exit": stragglers,
           "children_cpu_user_s": ru.ru_utime, "children_cpu_sys_s": ru.ru_stime,
           "children_cpu_total_s": ru.ru_utime + ru.ru_stime, "affinity": sorted(os.sched_getaffinity(0)),
           "rlimit_fsize": resource.getrlimit(resource.RLIMIT_FSIZE)}
    out["external_charge"] = reconcile(runid_file, out["children_cpu_total_s"])
    with open(report, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out))
    return rc if rc >= 0 else 128 - rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
