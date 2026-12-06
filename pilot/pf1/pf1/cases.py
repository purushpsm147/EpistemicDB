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
