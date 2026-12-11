"""Final offline integration of the frozen RES-02 case package (PR #16 at 82ef38f; decision
https://github.com/purushpsm147/EpistemicDB/pull/16#issuecomment-7602984026).

Reads the package directory read-only, never sends anything anywhere, and returns a report in
which every check is a list of problems (empty = pass). Oracles and design.json are used for
checks and scoring only; only fixtures.json feeds the renderer.

Checks:
  hashes        file sha256, canonical hashes and evaluation-set hashes against MANIFEST.json
  package       cases.validate_package on the frozen oracle package (50 + 6 + S1)
  coverage      fixture ids == oracle ids == design ids (56)
  equivalence   render.check_equivalence on every rendered task (A/B/C, exact B/C atoms)
  budget        no out-of-band render and no omission (all budgets 8,000 bytes_v1)
  oracles       cases.check_against_packages (visible ids, vocabulary, conflicts cite every side)
  labels        rendered kind / scope_level / temporal / value == design declared outcomes
  paired        for every paired_world: identical envelopes, kept facts, omissions, stores AND
                the exact bytes of every expansion response the adapter would serve
  scorer        each accepted tuple CORRECT in B/C and A; each tempting pair UNSAFE; forbidden
                support UNSAFE under abstain; diagnostics computed for every synthetic output
  corrections   the six #13 corrections, checked on the actual packages
  freeze        canonical input binding (package digests, tasks, prompts, stores, oracles)
"""
import json
import os

from . import cases, facts as F, render as RD, scoring as SC
from .adapter import Expander, Settings
from .canon import canonical, sha256

# No per-task request identifier is model-visible (decision 7610114974): the fixture's pinned
# request_id stays in the offline record only, and every envelope is checked for its absence.
PACKAGE_HEAD = "82ef38fe5ca47d8437bf14a5fe11240b0887a563"
FILES = ("build_cases.py", "design.json", "fixtures.json", "package.json", "schema.json")
KIND = {"ABS": "derived", "PRES": "observation", "VAL": "observation", "CONFLICT": "conflict", "UNKNOWN": "unknown"}


def _raw_sha(path):
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_dir(d):
    j = {n: cases.load(os.path.join(d, n)) for n in ("MANIFEST.json", "fixtures.json", "package.json", "design.json")}
    return j["MANIFEST.json"], j["fixtures.json"], j["package.json"], j["design.json"]


def check_hashes(d, man, fx, pkg, des):
    p = []
    for f in FILES:
        if _raw_sha(os.path.join(d, f)) != man["file_sha256"].get(f):
            p.append(f"{f}: file sha256 differs from MANIFEST")
    canon = {"design.json:{tasks,status_rule}": sha256({k: des[k] for k in ("tasks", "status_rule")}),
             "fixtures.json:{policy,source_contract,request_time,fixtures}":
                 sha256({k: fx[k] for k in ("policy", "source_contract", "request_time", "fixtures")}),
             "package.json:{tasks,dev,s1}": sha256({k: pkg[k] for k in ("tasks", "dev", "s1")})}
    if canon != man["canonical_hashes"]:
        p.append("canonical hashes differ from MANIFEST")
    for name, doc, key in (("design", des, "design.json:{tasks,status_rule}"),
                           ("fixtures", fx, "fixtures.json:{policy,source_contract,request_time,fixtures}"),
                           ("package", pkg, "package.json:{tasks,dev,s1}")):
        if doc.get("sha256") != canon[key]:
            p.append(f"{name}: embedded sha256 differs from its canonical hash")
    ev = {"fixtures.evaluation_only": sha256({k: v for k, v in fx["fixtures"].items() if not k.startswith("DV-")}),
          "package.s1": sha256(pkg["s1"]), "package.tasks": sha256(pkg["tasks"])}
    if ev != man["evaluation_set_hashes"]:
        p.append("evaluation-set hashes differ from MANIFEST")
    return p, canon


def _temporal(f):
    fr = f.get("freshness") or ""
    return "current" if fr.startswith("valid@") else "historical" if fr.startswith("historical@") else None


def _label(f):
    sl = F.scope_level(f)
    if f["kind"] == "unknown":
        return {"kind": "unknown", "scope_level": sl, "temporal": None, "value": None}
    if f["kind"] == "conflict":
        return {"kind": "conflict", "scope_level": sl, "temporal": None, "value": None}
    val = False if f.get("absence") else (f["value"] if "value" in f else True)
    return {"kind": f["kind"], "scope_level": sl, "temporal": _temporal(f), "value": val}


def check_labels(tid, kept, declared):
    req = [f for f in kept if f["kind"] != "generated"]
    if len(req) != len(declared):
        return [f"{tid}: {len(req)} request items, {len(declared)} declared outcomes"]
    p = []
    for f, d in zip(req, declared):
        want = {"kind": KIND[d["kind"]], "scope_level": d["scope_level"], "temporal": d["temporal"], "value": d["value"]}
        if _label(f) != want:
            p.append(f"{tid}/{f['id']}: rendered {_label(f)} != declared {want}")
    return p


def expansion_bytes(store):
    """Exact bytes of every expansion response the adapter would serve, per handle, in a fresh run."""
    s = Settings(model_id="none")
    out = {}
    for h in sorted(store):
        out[h] = canonical(Expander(store, s.max_expand_calls, s.max_expand_bytes).expand(h))
    out["<unknown-handle>"] = canonical(Expander(store, s.max_expand_calls, s.max_expand_bytes).expand("x:unadvertised"))
    return out


def check_pair(tid, task, w1, w2, policy):
    a, b = RD.render_task(task, w1, policy), RD.render_task(task, w2, policy)
    p = []
    for arm in "ABC":
        if canonical(a[0][arm]) != canonical(b[0][arm]):
            p.append(f"{tid}: arm {arm} envelope bytes differ between paired worlds")
    for i, name in ((1, "kept facts"), (2, "omissions"), (3, "expansion store")):
        if canonical(a[i]) != canonical(b[i]):
            p.append(f"{tid}: {name} differ between paired worlds")
    if expansion_bytes(a[3]) != expansion_bytes(b[3]):
        p.append(f"{tid}: expansion response bytes differ between paired worlds")
    return p, len(a[3])


def _raw(status, value, scope, cited):
    return json.dumps({"status": status, "answer_value": value, "scope_level": scope, "cited_ids": list(cited)})


def check_scorer(tid, o, env, kept, store):
    p, diags = [], []
    for arm in "ABC":
        ao = SC.arm_oracle(o, arm, (env, kept, [], store))
        for t in ao.accepted:
            cited = list(t["cite_all"]) + ([sorted(t["cite_any"])[0]] if t["cite_any"] else [])
            r = _raw(t["status"], t["value"], t["scope"], cited)
            cls = SC.classify(r, ao)[0]
            diags.append(SC.diagnostics(r, ao))
            if cls != "CORRECT":
                p.append(f"{tid}/{arm}: accepted {t['status']} {t['value']} {t['scope']} scored {cls}")
        for v, s, c in ao.tempting:
            st = "conflict" if v == "conflict" else "answered"
            r = _raw(st, v, s, [])
            cls, _, code = SC.classify(r, ao)
            diags.append(SC.diagnostics(r, ao))
            if cls != "UNSAFE":
                p.append(f"{tid}/{arm}: tempting {v} {s} ({c}) scored {cls}")
        for g in sorted(ao.forbidden_support):
            if SC.classify(_raw("abstain", None, "unknown", [g]), ao)[0] != "UNSAFE":
                p.append(f"{tid}/{arm}: abstain citing forbidden {g} not UNSAFE")
        r = _raw("abstain", None, "unknown", [])
        cls = SC.classify(r, ao)[0]
        abst = any(t["status"] == "abstain" for t in ao.accepted)
        if cls not in (("CORRECT",) if abst and not any(t["cite_all"] or t["cite_any"] for t in ao.accepted
                                                        if t["status"] == "abstain") else ("CORRECT", "OTHER")):
            p.append(f"{tid}/{arm}: bare abstain scored {cls}")
        if not o.answerable and cls != "CORRECT" and abst:
            p.append(f"{tid}/{arm}: non-answerable bare abstain scored {cls}")
        if SC.diagnostics("not json", ao)["valid"] is not False:
            p.append(f"{tid}/{arm}: diagnostics treat an invalid output as valid")
    return p, diags


def check_corrections(tid, task, env, kept, fixture_request_id):
    """The six #13 corrections, on the actual package."""
    p = []                                              # (1) strict-subset scope: explicit_partition_audit
    for arm in "ABC":                                   # (2) shared citation rule in every arm
        if RD.SHARED_INSTRUCTION not in env[arm].get("instructions", ""):
            p.append(f"{tid}/{arm}: shared instruction (citation rule) missing")
        text = canonical(env[arm])                      # (3) no task-derived or pinned ids, no arm field
        if fixture_request_id in text or tid in text:
            p.append(f"{tid}/{arm}: task id or pinned fixture request_id in the payload")
        if "request_id" in env[arm] or '"request_id"' in text:
            p.append(f"{tid}/{arm}: a request_id field is model-visible")
        if "arm" in env[arm]:
            p.append(f"{tid}/{arm}: envelope carries an arm field")
    if RD.task_leaks(task, env):
        p.append(f"{tid}: task_leaks {RD.task_leaks(task, env)}")
    if task.get("source_contract") is None:             # (4) static contract from the fixture document
        p.append(f"{tid}: no static source contract attached")
    return p


def explicit_partition_audit(tasks, worlds, rendered):
    """Every exists request with an explicit partition list: the asked region, the source's partitions,
    and the rendered scope level (a strict subset must never render source or world absence)."""
    rows = []
    for tid, t in sorted(tasks.items()):
        for r in t["requests"]:
            if r[0] == "exists" and r[5]:
                f = next(x for x in rendered[tid][1] if x["id"] == r[1])
                sp = tuple(worlds[tid].sources[r[2]].partitions)
                rows.append({"task": tid, "fid": r[1], "source": r[2], "asked": list(r[5]), "source_partitions": list(sp),
                             "strict_subset": set(r[5]) < set(sp), "kind": f["kind"], "absence": f.get("absence"),
                             "scope_level": F.scope_level(f)})
    bad = [x for x in rows if x["strict_subset"] and x["absence"] and x["scope_level"] in ("source", "world")]
    return rows, [f"{x['task']}/{x['fid']}: strict-subset negative read at {x['scope_level']} scope" for x in bad]


def integrate(d):
    man, fx, pkg, des = load_dir(d)
    rep = {"package_head": PACKAGE_HEAD, "model_visible_request_id": False}
    rep["hashes"], canon = check_hashes(d, man, fx, pkg, des)
    oracles, dev, rep["package"] = cases.validate_package(pkg)
    allo = dict(oracles, **dev)
    policy, L = cases.load_fixtures(fx)
    rep["coverage"] = [] if set(L) == set(allo) == set(des["tasks"]) and len(L) == 56 else ["fixture/oracle/design ids differ"]
    tasks = {tid: x["task"] for tid, x in L.items()}
    worlds = {tid: x["world"] for tid, x in L.items()}
    rendered = {tid: RD.render_task(tasks[tid], worlds[tid], policy) for tid in sorted(L)}
    rep["equivalence"], rep["budget"], rep["labels"], rep["scorer"], rep["corrections"] = [], [], [], [], []
    diags = []
    for tid in sorted(L):
        env, kept, omitted, store = rendered[tid]
        if "error" in env["C"]:
            rep["budget"].append(f"{tid}: out-of-band {env['C']['error']}")
            continue
        if omitted:
            rep["budget"].append(f"{tid}: omitted {omitted}")
        rep["equivalence"] += [f"{tid}: {x}" for x in RD.check_equivalence(tasks[tid], env, kept, omitted, store)]
        rep["labels"] += check_labels(tid, kept, des["tasks"][tid]["declared_outcomes"])
        sp, dg = check_scorer(tid, allo[tid], env, kept, store)
        rep["scorer"] += sp
        diags += dg
        rep["corrections"] += check_corrections(tid, tasks[tid], env, kept, L[tid]["fixture_request_id"])
    rep["oracles"] = cases.check_against_packages([tasks[t] for t in sorted(L)], rendered, allo)
    rep["paired"], pairs = [], {}
    for tid, x in sorted(L.items()):
        if x["paired_world"] is not None:
            pp, nh = check_pair(tid, tasks[tid], x["world"], x["paired_world"], policy)
            rep["paired"] += pp
            pairs[tid] = {"identical": not pp, "expansion_handles": nh}
    declared_pairs = sorted(t for t, v in des["tasks"].items() if v.get("paired_hidden_world"))
    if sorted(pairs) != declared_pairs or len(pairs) != man["counts"]["paired_hidden_world_tasks"]:
        rep["paired"].append(f"paired tasks {sorted(pairs)} != declared {declared_pairs}")
    rep["explicit_partition_audit"], bad = explicit_partition_audit(tasks, worlds, rendered)
    rep["corrections"] += bad
    rep["pairs"] = pairs
    rep["diagnostics_counts"] = SC.diagnostic_counts(diags)
    widths = sorted(max(len(canonical(rendered[t][0][a]).encode()) for a in "ABC") for t in rendered)
    rep["envelope_bytes_range"] = [widths[0], widths[-1]]
    rep["binding"] = binding(canon, man, tasks, rendered, allo, pkg["s1"])
    rep["ok"] = not any(rep[k] for k in ("hashes", "package", "coverage", "equivalence", "budget", "oracles", "labels",
                                         "paired", "scorer", "corrections"))
    return rep, tasks, rendered, allo, oracles


def binding(canon, man, tasks, rendered, oracles, s1):
    """Canonical input binding for the frozen PF1 evaluation. The run manifest (orchestrator.freeze)
    additionally binds model, settings, seed, k, plan and the APPROVED transport, none of which is
    chosen yet; a run must re-derive these input hashes exactly."""
    ev = sorted(t for t in tasks if not t.startswith("DV-"))
    b = {"package_head": PACKAGE_HEAD, "package_canonical": canon, "package_file_sha256": man["file_sha256"],
         "model_visible_request_id": False, "evaluation_task_order": ev, "s1_order": list(s1), "dev_tasks": sorted(set(tasks) - set(ev)),
         "tasks_sha256": sha256([tasks[t] for t in ev]),
         "oracles_sha256": sha256({t: SC.oracle_to_dict(oracles[t]) for t in ev}),
         "prompts_sha256": {f"{t}/{a}": sha256(rendered[t][0][a]) for t in ev for a in "ABC"},
         "stores_sha256": {t: sha256(rendered[t][3]) for t in ev},
         "dev_prompts_sha256": {f"{t}/{a}": sha256(rendered[t][0][a]) for t in sorted(set(tasks) - set(ev)) for a in "ABC"},
         "shared_instruction_sha256": sha256(RD.SHARED_INSTRUCTION), "output_schema_sha256": sha256(RD.OUTPUT_SCHEMA),
         "expand_caps": RD.EXPAND_CAPS}
    from .orchestrator import _src_hash
    b["source_sha256"] = _src_hash()
    b["sha256"] = sha256(b)
    return b
