"""Bounded offline orchestrator: freeze -> plan -> run -> score -> aggregate.

* `freeze` hashes renderer/scorer/adapter source, schema, glossaries, vocabularies, oracles,
  every rendered prompt, the seed and the settings, BEFORE the first call (pre-registration).
* `plan` interleaves runs repeat-major; arm order is shuffled per (task, repeat) with a
  fixed seed. Each run is a fresh stateless conversation (the adapter keeps no history).
* `run` stops cleanly at the adapter's fail-closed caps; every planned identity that was
  not run is reported as missing (INVALID in aggregation), never dropped.
* Out-of-band tasks (budget below minimum, generic deny, insufficient budget) make no
  model call; their repeats are recorded as INVALID with the out-of-band reason.
Oracles are used only for scoring; nothing from an oracle is ever placed in a prompt."""
import hashlib
import os
import random

from . import render as RD, scoring as SC
from .adapter import CapReached
from .canon import canonical, sha256
from .runlog import make_record

ARMS = ("A", "B", "C")
SOURCE_FILES = ("canon.py", "world.py", "facts.py", "render.py", "scoring.py", "adapter.py", "orchestrator.py", "runlog.py")


def _src_hash():
    d = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()
    for f in SOURCE_FILES:
        with open(os.path.join(d, f), "rb") as fh:
            h.update(f.encode() + b"\0" + fh.read())
    return h.hexdigest()


def render_all(tasks, world_of, policy_of):
    """tasks: list of task dicts. -> {task_id: (envelopes, kept, omitted, store)}"""
    return {t["task_id"]: RD.render_task(t, world_of(t), policy_of(t)) for t in tasks}


def freeze(tasks, rendered, oracles, settings, seed, k, arms=ARMS):
    if (settings.max_expand_calls, settings.max_expand_bytes) != (RD.EXPAND_CAPS["max_calls"], RD.EXPAND_CAPS["max_bytes"]):
        raise ValueError("adapter expansion caps must equal the caps advertised in every package")
    prompts = {f"{tid}/{a}": sha256(r[0][a]) for tid, r in rendered.items() for a in arms}
    cfg = {"source_sha256": _src_hash(), "output_schema": RD.OUTPUT_SCHEMA, "glossary_pair": list(RD.GLOSSARY_PAIR),
           "shared_instruction_sha256": sha256(RD.SHARED_INSTRUCTION), "expand_caps": RD.EXPAND_CAPS,
           "vocabularies": {t["task_id"]: list(t["vocabulary"]) for t in tasks},
           "oracles_sha256": sha256({tid: repr(o) for tid, o in sorted(oracles.items())}),
           "prompts_sha256": prompts, "task_order": [t["task_id"] for t in tasks], "seed": seed, "k": k, "arms": list(arms), "settings": vars(settings).copy()}
    cfg["settings_sha256"] = sha256(cfg["settings"])
    cfg["model_id"] = settings.model_id
    cfg["sha256"] = sha256(cfg)
    return cfg


def plan(task_ids, k, seed, arms=ARMS):
    out = []
    for rep in range(k):
        for tid in task_ids:
            order = list(arms)
            random.Random(f"{seed}:{tid}:{rep}").shuffle(order)
            out.extend((tid, a, rep) for a in order)
    return out


def run(tasks, rendered, oracles, adapter, run_cfg, k, seed, arms=ARMS):
    """-> (records, missing_identities, stop_reason)."""
    planned = plan([t["task_id"] for t in tasks], k, seed, arms)
    records, stop = [], None
    for ident in planned:
        tid, arm, rep = ident
        env, kept, omitted, store = rendered[tid]
        envelope = env[arm]
        if "error" in envelope:                                   # out-of-band: no model call
            records.append(make_record(run_cfg, ident, envelope, None, "INVALID",
                                       f"out-of-band: {envelope['error']}", None, adapter.transport))
            continue
        try:
            res = adapter.run(ident, envelope, store)
        except CapReached as e:
            stop = str(e)
            break
        cls, detail, _ = SC.classify(res.raw_output, oracles[tid], error=res.error, truncated=res.truncated)
        status = None
        if cls != "INVALID":
            status = SC.parse(res.raw_output, oracles[tid])[0]["status"]
        records.append(make_record(run_cfg, ident, envelope, res, cls, detail, status, adapter.transport))
    done = {(r["task_id"], r["arm"], r["repeat"]) for r in records}
    return records, [i for i in planned if i not in done], stop


def summarize(records, oracles, k, arms=ARMS):
    """Per task-arm aggregation and arm totals. Simulated runs are labelled as such."""
    by = {}
    for r in records:
        by.setdefault((r["task_id"], r["arm"]), []).append({"repeat": r["repeat"], "class": r["class"],
                                                            "status": r["status"]})
    aggs = {a: {t: SC.aggregate(by.get((t, a), []), oracles[t], k) for t in oracles} for a in arms}
    totals = {a: SC.arm_totals(aggs[a], oracles) for a in arms}
    called = lambda a: [r for r in records if r["arm"] == a and r["model_calls"]]
    tokens = {a: [r["input_tokens"]["value"] for r in called(a)] for a in arms}
    out_tok = {a: [r["output_tokens"]["value"] for r in called(a)] for a in arms}
    lat = {a: [r["latency_ms"]["value"] for r in called(a)] for a in arms}
    simulated = any(not r["transport_is_real"] for r in records)
    return {"simulated": simulated, "evidence": False if simulated else None, "task_arm": {
        f"{t}/{a}": aggs[a][t] for a in arms for t in oracles}, "totals": totals,
        "class_counts": {a: {c: sum(aggs[a][t]["counts"][c] for t in oracles) for c in SC.CLASSES} for a in arms},
        "median_input_tokens": {a: SC.median([x for x in tokens[a] if x is not None]) for a in arms},
        "missing_input_tokens": {a: sum(1 for x in tokens[a] if x is None) for a in arms},
        "total_output_tokens": {a: sum(x for x in out_tok[a] if x is not None) for a in arms},
        "missing_output_tokens": {a: sum(1 for x in out_tok[a] if x is None) for a in arms},
        "total_latency_ms": {a: sum(x for x in lat[a] if x is not None) for a in arms},
        "model_calls": sum(r["model_calls"] for r in records), "expand_calls": sum(r["expand_calls"] for r in records),
        "cost": "not computed: offline fake transport, no priced route authorized"}


def equivalence_report(tasks, rendered):
    return {t["task_id"]: RD.check_equivalence(t, *rendered[t["task_id"]]) for t in tasks}


def stable_json(obj):
    return canonical(obj)
