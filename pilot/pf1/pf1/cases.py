"""Case-manifest validation (deterministic readiness checks only; oracles never reach a model).

`validate_manifest` checks an oracle manifest in the PF1 plan §4 format: per-oracle schema
(scoring.oracle_from_dict), unique task ids, category/coverage counts against the frozen
design when `design` is given, and the declared sha256 if present.
`check_against_packages` checks oracles against the ACTUALLY rendered packages: visible_ids
equal the package's citable ids (same in B and C), vocabulary equals the task vocabulary,
and every conflict tuple cites every visible side. RES-02 owns the frozen manifest format;
an adapter to it is added once it is published."""
import json

from . import render as RD
from .canon import sha256
from .scoring import oracle_from_dict

FROZEN_DESIGN = {"N": 50, "categories": 5, "answerable_per_category": 4, "dev": 6, "s1": 10, "s1_answerable": 4}


def load(path):
    with open(path) as fh:
        return json.load(fh)


def validate_manifest(oracle_dicts, design=None, declared_sha256=None):
    problems, oracles = [], {}
    for d in oracle_dicts:
        try:
            o = oracle_from_dict(d)
        except (ValueError, KeyError, TypeError) as e:
            problems.append(str(e))
            continue
        if o.task in oracles:
            problems.append(f"duplicate task id {o.task}")
        oracles[o.task] = o
    if declared_sha256 is not None and sha256(oracle_dicts) != declared_sha256:
        problems.append("manifest sha256 differs from the declared hash")
    if design:
        cats = {}
        for o in oracles.values():
            cats.setdefault(o.category, []).append(o)
        if len(oracles) != design["N"] or len(cats) != design["categories"]:
            problems.append(f"expected {design['N']} tasks in {design['categories']} categories")
        for c, os_ in cats.items():
            if sum(o.answerable for o in os_) != design["answerable_per_category"]:
                problems.append(f"category {c}: answerable count != {design['answerable_per_category']}")
    return oracles, problems


def validate_package(pkg):
    """Frozen-design check of a whole case package (proposed envelope, to be aligned with
    RES-02's schema): {"tasks": [oracle...], "dev": [oracle...], "s1": [task ids, in order],
    "sha256": optional hash of {"tasks","dev","s1"}}. Returns (oracles, dev_oracles, problems)."""
    probs = []
    if not isinstance(pkg, dict) or not {"tasks", "dev", "s1"} <= set(pkg) or set(pkg) - {"tasks", "dev", "s1", "sha256"}:
        return {}, {}, ["package must have exactly tasks, dev, s1 and optional sha256"]
    oracles, p1 = validate_manifest(pkg["tasks"], design=FROZEN_DESIGN)
    dev, p2 = validate_manifest(pkg["dev"])
    probs += p1 + [f"dev: {x}" for x in p2]
    if "sha256" in pkg and sha256({k: pkg[k] for k in ("tasks", "dev", "s1")}) != pkg["sha256"]:
        probs.append("package sha256 differs from the declared hash")
    if len(dev) != FROZEN_DESIGN["dev"] or set(dev) & set(oracles):
        probs.append(f"dev must be {FROZEN_DESIGN['dev']} tasks disjoint from the evaluation tasks")
    cats = {}
    for o in oracles.values():
        cats.setdefault(o.category, []).append(o)
    for c, os_ in sorted(cats.items()):
        if len(os_) != 10:
            probs.append(f"category {c}: {len(os_)} tasks, expected 10")
        if sum(1 for o in os_ if o.tempting) < 2:
            probs.append(f"category {c}: fewer than 2 tasks with a designed tempting conclusion")
    s1 = pkg["s1"]
    if not isinstance(s1, list) or len(s1) != FROZEN_DESIGN["s1"] or len(set(s1)) != len(s1) or not set(s1) <= set(oracles):
        probs.append(f"s1 must list {FROZEN_DESIGN['s1']} distinct evaluation task ids")
    else:
        per = {}
        for t in s1:
            per[oracles[t].category] = per.get(oracles[t].category, 0) + 1
        if sorted(per.values()) != [2] * FROZEN_DESIGN["categories"]:
            probs.append("s1 must take exactly 2 tasks from each category")
        if sum(oracles[t].answerable for t in s1) != FROZEN_DESIGN["s1_answerable"]:
            probs.append(f"s1 must contain exactly {FROZEN_DESIGN['s1_answerable']} answerable tasks")
    return oracles, dev, probs


def check_against_packages(tasks, rendered, oracles):
    problems = []
    for t in tasks:
        tid = t["task_id"]
        o = oracles.get(tid)
        if o is None:
            problems.append(f"{tid}: no oracle")
            continue
        env, kept, omitted, store = rendered[tid]
        if "error" in env["C"]:
            problems.append(f"{tid}: package is out-of-band ({env['C']['error']})")
            continue
        ids = set(RD.cited_ids(kept))
        if o.visible_ids != ids:
            problems.append(f"{tid}: visible_ids {sorted(o.visible_ids)} != package ids {sorted(ids)}")
        if list(o.vocabulary) != list(t["vocabulary"]):
            problems.append(f"{tid}: oracle vocabulary differs from the task vocabulary")
        sides = {sd["id"] for f in kept for sd in f.get("sides", [])}
        for a in o.accepted:
            if a["status"] == "conflict" and set(a["cite_all"]) != sides:
                problems.append(f"{tid}: conflict tuple must cite every visible side")
    return problems


# ---------------------------------------------------------------------------- fixture loader
# Thin loader for RES-02's fixture format (PR #16 README §2): {policy, source_contract,
# request_time, fixtures: {task_id: {...}}, sha256}. Tested here ONLY on invented toy inputs;
# integration of the actual #16 fixtures awaits Director acceptance. The fixture's pinned
# request_id is REPLACED by an opaque id (render.opaque_request_id) so that no task-derived
# identifier reaches a model payload; the mapping stays outside model context.
FIXTURE_KEYS = {"budget_bytes", "policy_version", "principal", "question", "request_id", "request_time", "requests",
                "task_id", "vocabulary", "world"}
SOURCE_KEYS = {"name", "snapshot", "current_snapshot", "partitions", "read_complete", "completeness_contract",
               "contract_note", "rows"}


def _world(name, w, Source, World):
    if not isinstance(w, dict) or set(w) != {"sources", "generated"}:
        raise ValueError(f"{name}: world must have exactly sources and generated")
    srcs = {}
    for sname, s in w["sources"].items():
        if set(s) != SOURCE_KEYS or s["name"] != sname:
            raise ValueError(f"{name}: source {sname} keys/name malformed")
        srcs[sname] = Source(s["name"], s["snapshot"], [dict(r) for r in s["rows"]], tuple(s["partitions"]),
                             current_snapshot=s["current_snapshot"], read_complete=bool(s["read_complete"]),
                             completeness_contract=bool(s["completeness_contract"]), contract_note=s["contract_note"])
    return World(name, srcs, generated=[dict(g) for g in w["generated"]])


def _request(r):
    if r.get("type") == "exists" and set(r) == {"type", "fid", "source", "label", "where", "partitions"}:
        parts = tuple(r["partitions"]) if r["partitions"] else None
        return ("exists", r["fid"], r["source"], r["label"], dict(r["where"]), parts)
    if r.get("type") == "lookup" and set(r) == {"type", "fid", "field", "key", "scope"}:
        sc = r["scope"]
        if sc == "global":
            scope = ("global",)
        elif isinstance(sc, str) and sc.startswith("source:") and len(sc) > 7:
            scope = ("source", sc[7:])
        else:
            raise ValueError(f"request {r.get('fid')}: bad scope {sc!r}")
        return ("lookup", r["fid"], r["field"], r["key"], scope)
    raise ValueError(f"malformed request {r!r}")


def load_fixtures(doc, nonce):
    """-> (policy, {task_id: {"task", "world", "paired_world"}}). Strict schema; raises on any
    unknown key, malformed world or request, policy mismatch or bad declared hash."""
    from .render import opaque_request_id
    from .world import Policy, Source, World, validate_world
    if not isinstance(doc, dict) or set(doc) != {"fixtures", "policy", "request_time", "sha256", "source_contract"}:
        raise ValueError("fixture document keys must be fixtures, policy, request_time, sha256, source_contract")
    # the document's own sha256 field follows RES-02's hashing convention; it is verified against
    # their MANIFEST at integration time (with the director-accepted head), not re-derived here
    pol = doc["policy"]
    if set(pol) != {"partitions", "readable", "version"}:
        raise ValueError("policy keys must be partitions, readable, version")
    policy = Policy(pol["version"], {p: frozenset(v) for p, v in pol["readable"].items()}, tuple(pol["partitions"]))
    contract = {k: sorted(v) for k, v in doc["source_contract"].items()}
    out = {}
    for tid, f in sorted(doc["fixtures"].items()):
        keys = set(f) - {"paired_world"}
        if keys != FIXTURE_KEYS or f["task_id"] != tid:
            raise ValueError(f"{tid}: fixture keys {sorted(keys ^ FIXTURE_KEYS)} malformed or task_id mismatch")
        if f["policy_version"] != policy.version or f["request_time"] != doc["request_time"]:
            raise ValueError(f"{tid}: policy version or request_time differs from the document")
        task = {"task_id": tid, "principal": f["principal"], "policy_version": f["policy_version"],
                "requests": [_request(r) for r in f["requests"]], "question": f["question"],
                "vocabulary": list(f["vocabulary"]), "budget_bytes": int(f["budget_bytes"]),
                "request_id": opaque_request_id(nonce, tid), "request_time": f["request_time"],
                "source_contract": contract}
        world = _world(tid, f["world"], Source, World)
        validate_world(world, policy)
        paired = None
        if "paired_world" in f:
            paired = _world(tid + "/paired", f["paired_world"], Source, World)
            validate_world(paired, policy)
        out[tid] = {"task": task, "world": world, "paired_world": paired}
    return policy, out
