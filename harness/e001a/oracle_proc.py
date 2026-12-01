"""Isolated oracle process: python -m e001a.oracle_proc {A|B} WORLD.pkl QUERIES.json OUT.json

Runs in its own interpreter so oracle code and policy code never share a
process (protocol §4.4; smoke check 7)."""
import json
import pickle
import sys


def _jsonable(v):
    if isinstance(v, tuple):
        return [_jsonable(x) for x in v]
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    return v


def _evaluator(which):
    if which == "A":
        from .oracle_a import evaluate
    elif which == "B":
        from .oracle_b import evaluate
    else:
        raise SystemExit("evaluator must be A or B")
    return evaluate


def _job(evaluate, wpath, qpath, opath):
    import time
    with open(wpath, "rb") as fh:
        w = pickle.load(fh)
    with open(qpath) as fh:
        queries = json.load(fh)
    stats = {}
    c0 = time.process_time()
    res = evaluate(w, queries, stats)
    stats["cpu_total"] = time.process_time() - c0
    stats["cpu_value"] = stats["cpu_total"] - stats["cpu_auth"]
    with open(opath, "w") as fh:
        json.dump({"answers": {k: [_jsonable(v[0]), bool(v[1]), bool(v[2])] for k, v in res.items()},
                   "stats": stats}, fh, sort_keys=True)


def serve(which):
    """Persistent isolated worker (Order 003-R, permitted batching): one interpreter per
    evaluator, reading one job per stdin line ("WORLD.pkl QUERIES.json OUT.json") and
    answering "ok" or "err ..." per line. Each job unpickles its own world; nothing is
    cached across jobs, so answers are identical to the one-shot mode."""
    evaluate = _evaluator(which)
    for line in sys.stdin:
        parts = line.split()
        if not parts:
            continue
        try:
            _job(evaluate, *parts)
            sys.stdout.write("ok\n")
        except Exception as e:                 # report and keep serving; the runner raises
            sys.stdout.write("err %s\n" % repr(e).replace("\n", " "))
        sys.stdout.flush()
    return 0


def main(argv):
    if argv and argv[0] == "--serve":
        return serve(argv[1])
    which, wpath, qpath, opath = argv
    _job(_evaluator(which), wpath, qpath, opath)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
