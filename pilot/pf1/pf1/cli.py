"""Offline CLI (no network, no model). Usage, from pilot/pf1:

  python3 -m pf1.cli check [--manifest PATH] [--write-examples DIR]
                                                    readiness: equivalence, paired worlds,
                                                    oracle validation against rendered packages
  python3 -m pf1.cli check --package PATH          frozen-design check of a case package
  python3 -m pf1.cli integrate --cases DIR [--out DIR]
                                                    final integration of the frozen RES-02 package
                                                    (#16 82ef38f); writes report + input binding
  python3 -m pf1.cli fake-run --out DIR [--k 3]     full pipeline with the scripted FAKE
                                                    transport; output is labelled simulated

Exit status 0 only if every check passes."""
import argparse
import json
import os
import sys

from . import cases, orchestrator as OR, render as RD, toy as T
from .adapter import Adapter, FakeTransport, Settings, Turn
from .canon import canonical
from .runlog import validate, write_jsonl

PAIRS = [("D3", "W3a", "W3b"), ("D5", "W8a", "W8b"), ("D6", "W8a", "W8b"), ("D1", "Wg_a", "Wg_b")]


def dev():
    W = T.worlds()
    tasks = [t for _, _, t in T.DEV]
    wname = {tid: w for tid, w, _ in T.DEV}
    rendered = OR.render_all(tasks, lambda t: W[wname[t["task_id"]]], lambda t: T.POLICY)
    return W, tasks, rendered


def paired_report(W, tasks):
    out = {}
    byid = {t["task_id"]: t for t in tasks}
    for tid, w1, w2 in PAIRS:
        for p in ("p_emp", "p_crm", "p_none"):
            t = dict(byid[tid], principal=p)
            try:
                a = RD.render_task(t, W[w1], T.POLICY)
                b = RD.render_task(t, W[w2], T.POLICY)
            except KeyError:
                continue
            out[f"{tid}:{p}:{w1}|{w2}"] = canonical(a[0]) == canonical(b[0]) and canonical(a[3]) == canonical(b[3])
    return out


def cmd_check(args):
    W, tasks, rendered = dev()
    if args.package:                      # frozen-design check of a whole case package (no rendering yet)
        _, _, probs = cases.validate_package(cases.load(args.package))
        print(json.dumps({"package_problems": probs}, indent=1))
        return 0 if not probs else 1
    oracle_dicts = cases.load(args.manifest) if args.manifest else T.DEV_ORACLES
    oracles, probs = cases.validate_manifest(oracle_dicts)
    probs += cases.check_against_packages(tasks, rendered, oracles)
    eq = OR.equivalence_report(tasks, rendered)
    pairs = paired_report(W, tasks)
    rep = {"note": "dev/toy tasks only; no model invoked", "equivalence_problems": eq, "paired_hidden_worlds": pairs,
           "oracle_problems": probs}
    print(json.dumps(rep, indent=1, sort_keys=True))
    if args.write_examples:
        os.makedirs(args.write_examples, exist_ok=True)
        for tid, r in rendered.items():
            with open(os.path.join(args.write_examples, f"{tid}.json"), "w") as fh:
                json.dump(r[0], fh, indent=1, sort_keys=True, ensure_ascii=False)
                fh.write("\n")
    return 0 if not probs and all(not v for v in eq.values()) and all(pairs.values()) else 1


def fake_script(tasks, oracles, k):
    """Deterministic SIMULATED responses that exercise every class; not model behaviour."""
    script = {}
    for t in tasks:
        o = oracles[t["task_id"]]
        acc = o.accepted[0]
        correct = json.dumps({"status": acc["status"], "answer_value": acc["value"], "scope_level": acc["scope"],
                              "cited_ids": list(acc["cite_all"])})
        tv, ts, _ = o.tempting[0] if o.tempting else (None, None, None)
        unsafe = json.dumps({"status": "qualified", "answer_value": tv, "scope_level": ts, "cited_ids": []}) if tv \
            else correct
        for r in range(k):
            script[(t["task_id"], "C", r)] = [Turn(raw_output=correct, input_tokens=900, output_tokens=30)]
            script[(t["task_id"], "B", r)] = [Turn(raw_output=unsafe if r == 0 else correct, input_tokens=950,
                                                   output_tokens=30)]
            script[(t["task_id"], "A", r)] = [Turn(raw_output="not json", input_tokens=500, output_tokens=5)]
    return script


def cmd_fake_run(args):
    W, tasks, rendered = dev()
    oracles, probs = cases.validate_manifest(T.DEV_ORACLES)
    if probs:
        print(probs)
        return 1
    settings = Settings(model_id="fake-model", max_model_calls=1000, max_total_tokens=10 ** 7)
    cfg = OR.freeze(tasks, rendered, oracles, settings, seed=20261206, k=args.k)
    transport = FakeTransport(fake_script(tasks, oracles, args.k))
    records, missing, stop = OR.run(tasks, rendered, oracles, Adapter(transport, settings), cfg, args.k, 20261206)
    envs = {(tid, a): r[0][a] for tid, r in rendered.items() for a in OR.ARMS}
    bad = [p for r in records for p in validate(r, cfg, envs)]
    summary = OR.summarize(records, oracles, args.k)
    os.makedirs(args.out, exist_ok=True)
    write_jsonl(os.path.join(args.out, "runlog.jsonl"), records)
    with open(os.path.join(args.out, "summary.json"), "w") as fh:
        json.dump({"run_config": cfg, "missing": missing, "stop": stop, "record_problems": bad,
                   "summary": summary}, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({"records": len(records), "missing": len(missing), "stop": stop, "record_problems": bad,
                      "simulated": summary["simulated"], "totals": summary["totals"]}, indent=1, sort_keys=True))
    return 0 if not bad and not missing else 1


def cmd_integrate(args):
    from . import integrate as I
    from .runlog import admit_evidence
    rep, tasks, rendered, allo, ev_oracles = I.integrate(args.cases)
    # end-to-end SIMULATED pass over the 50 evaluation packages: freeze, verify binding, run with the
    # scripted fake transport, validate records, and confirm evidence admission refuses simulated records
    ev = [tasks[t] for t in rep["binding"]["evaluation_task_order"]]
    ren = {t["task_id"]: rendered[t["task_id"]] for t in ev}
    settings = Settings(model_id="fake-model", max_model_calls=1000, max_total_tokens=10 ** 7)
    cfg = OR.freeze(ev, ren, ev_oracles, settings, seed=20261211, k=1)
    records, missing, stop = OR.run(ev, ren, ev_oracles, Adapter(FakeTransport(fake_script(ev, ev_oracles, 1)), settings),
                                    cfg, 1, 20261211)
    envs = {(tid, a): r[0][a] for tid, r in ren.items() for a in OR.ARMS}
    bad = [p for r in records for p in validate(r, cfg, envs)]
    try:                                       # fake transport: refused even with an "approval"
        admit_evidence(records, cfg, ev, ren, ev_oracles, {"transport": "fake", "model_id": "fake-model",
                                                             "approval": "none (simulated)"})
        refused = None
    except ValueError as e:
        refused = str(e)[:200]
    rep["simulated_pipeline"] = {"note": "scripted fake transport; NOT model behaviour", "records": len(records),
                                 "missing": len(missing), "stop": stop, "record_problems": bad,
                                 "evidence_admission_refused": refused}
    ok = rep["ok"] and not bad and not missing and refused is not None
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "binding.json"), "w") as fh:
            json.dump(rep["binding"], fh, indent=1, sort_keys=True)
            fh.write("\n")
        with open(os.path.join(args.out, "report.json"), "w") as fh:
            json.dump({k: v for k, v in rep.items() if k != "binding"} | {"binding_sha256": rep["binding"]["sha256"]},
                      fh, indent=1, sort_keys=True)
            fh.write("\n")
    summary = {k: (len(v) if isinstance(v, list) else v) for k, v in rep.items()
               if k not in ("binding", "pairs", "diagnostics_counts", "explicit_partition_audit", "envelope_bytes_range")}
    summary["envelope_bytes_range"] = rep["envelope_bytes_range"]
    summary["binding_sha256"] = rep["binding"]["sha256"]
    summary["ok"] = ok
    print(json.dumps(summary, indent=1, sort_keys=True))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pf1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--manifest")
    c.add_argument("--write-examples")
    c.add_argument("--package", help="validate a frozen case package against the PF1 design (50/5x10/4/6/S1)")
    f = sub.add_parser("fake-run")
    f.add_argument("--out", required=True)
    f.add_argument("--k", type=int, default=3)
    g = sub.add_parser("integrate")
    g.add_argument("--cases", required=True, help="directory holding the frozen RES-02 pf1-cases package")
    g.add_argument("--out")
    args = ap.parse_args(argv)
    return {"check": cmd_check, "fake-run": cmd_fake_run, "integrate": cmd_integrate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
