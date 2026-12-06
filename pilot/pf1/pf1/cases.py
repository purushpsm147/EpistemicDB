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
