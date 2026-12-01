"""Process-group wall-clock watchdog for the single Stage A run (Order 003-A).
usage: python3 watchdog.py WALL_S GRACE_S REPORT.json -- cmd args...
Starts cmd in a new session/process group; at WALL_S sends SIGTERM to the whole group,
then SIGKILL after GRACE_S; after the command exits, SIGKILLs any surviving group member.
Writes wall time, exit status and CPU of all waited-for descendants (RUSAGE_CHILDREN)."""
import json, os, resource, signal, subprocess, sys, time

wall, grace, report = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
cmd = sys.argv[sys.argv.index("--") + 1:]
t0 = time.monotonic()
p = subprocess.Popen(cmd, start_new_session=True)
pgid = os.getpgid(p.pid)
killed = None
try:
    rc = p.wait(timeout=wall)
except subprocess.TimeoutExpired:
    killed = "SIGTERM_at_wall_limit"
    os.killpg(pgid, signal.SIGTERM)
    try:
        rc = p.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        killed = "SIGKILL_after_grace"
        os.killpg(pgid, signal.SIGKILL)
        rc = p.wait()
try:
    os.killpg(pgid, signal.SIGKILL)       # no stragglers left in the group
    stragglers = True
except ProcessLookupError:
    stragglers = False
ru = resource.getrusage(resource.RUSAGE_CHILDREN)
out = {"cmd": cmd, "wall_seconds": time.monotonic() - t0, "returncode": rc, "watchdog_action": killed,
       "group_members_killed_after_exit": stragglers, "children_cpu_user_s": ru.ru_utime,
       "children_cpu_sys_s": ru.ru_stime, "children_cpu_total_s": ru.ru_utime + ru.ru_stime,
       "affinity": sorted(os.sched_getaffinity(0)),
       "rlimit_fsize": resource.getrlimit(resource.RLIMIT_FSIZE)}
with open(report, "w") as fh:
    json.dump(out, fh, indent=1)
print(json.dumps(out))
sys.exit(rc if rc >= 0 else 128 - rc)
