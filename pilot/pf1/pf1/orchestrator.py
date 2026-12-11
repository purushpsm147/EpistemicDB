"""Bounded offline orchestrator: freeze -> verify binding -> plan -> run -> score -> aggregate.

* `freeze` canonically hashes (hash-seed independent) the source files, schema, glossaries,
  vocabularies, oracles (`scoring.oracle_to_dict`), every rendered prompt AND expansion store,
  the task order, the exact plan, the seed, k and the full adapter settings.
* `run` recomputes the freeze from the objects it is actually given (tasks, rendered
  packages, oracles, the adapter's settings, seed, k) and refuses to send anything if it
  differs from the frozen manifest.
* Each record carries the full request/response transcript and its hash, attempted calls and
  partial usage. A stage stop (cap, missing usage, transport failure) keeps the partial run's
  record and lists every unrun identity as missing.
* Out-of-band tasks make no model call; their repeats are INVALID with the reason.
Oracles are used only for scoring; nothing from an oracle is placed in any prompt."""
import hashlib
import os
import random

from . import render as RD, scoring as SC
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
    return {t["task_id"]: RD.render_task(t, world_of(t), policy_of(t)) for t in tasks}


def plan(task_ids, k, seed, arms=ARMS):
    out = []
    for rep in range(k):
        for tid in task_ids:
            order = list(arms)
            random.Random(f"{seed}:{tid}:{rep}").shuffle(order)
            out.extend((tid, a, rep) for a in order)
    return out


def freeze(tasks, rendered, oracles, settings, seed, k, arms=ARMS, transport="fake"):
    if (settings.max_expand_calls, settings.max_expand_bytes) != (RD.EXPAND_CAPS["max_calls"], RD.EXPAND_CAPS["max_bytes"]):
        raise ValueError("adapter expansion caps must equal the caps advertised in every package")
    ids = [t["task_id"] for t in tasks]
    if len(ids) != len(set(ids)) or set(ids) != set(rendered) or set(ids) != set(oracles):
        raise ValueError("tasks, rendered packages and oracles must cover the same unique task ids")
    cfg = {"source_sha256": _src_hash(), "output_schema": RD.OUTPUT_SCHEMA, "glossary_pair": list(RD.GLOSSARY_PAIR),
           "shared_instruction_sha256": sha256(RD.SHARED_INSTRUCTION), "expand_caps": RD.EXPAND_CAPS,
           "tasks_sha256": sha256(tasks), "task_order": ids,
           "vocabularies": {t["task_id"]: list(t["vocabulary"]) for t in tasks},
           "oracles_sha256": sha256({tid: SC.oracle_to_dict(o) for tid, o in sorted(oracles.items())}),
           "prompts_sha256": {f"{tid}/{a}": sha256(r[0][a]) for tid, r in sorted(rendered.items()) for a in arms},
           "stores_sha256": {tid: sha256(r[3]) for tid, r in sorted(rendered.items())},
           "plan_sha256": sha256(plan(ids, k, seed, arms)), "seed": seed, "k": k, "arms": list(arms),
           "settings": dict(vars(settings)), "transport": transport}
    cfg["settings_sha256"] = sha256(cfg["settings"])
    cfg["model_id"] = settings.model_id
    cfg["sha256"] = sha256(cfg)
    return cfg


def manifest_digest_ok(run_cfg):
    return isinstance(run_cfg, dict) and run_cfg.get("sha256") == sha256({k: v for k, v in run_cfg.items() if k != "sha256"})


def verify_binding(run_cfg, tasks, rendered, oracles, settings, seed, k, arms=ARMS, transport="fake"):
    """The COMPLETE canonical manifest must equal the one recomputed from the actual inputs, and
    its digest must be the digest of its own contents (an edited field with a stale digest fails)."""
    if not manifest_digest_ok(run_cfg):
        raise ValueError("frozen manifest digest does not match its contents")
    again = freeze(tasks, rendered, oracles, settings, seed, k, arms, transport)
    if canonical(again) != canonical(run_cfg):
        diff = sorted(key for key in set(again) | set(run_cfg) if again.get(key) != run_cfg.get(key))
        raise ValueError(f"run inputs do not match the frozen manifest: {diff}")


def run(tasks, rendered, oracles, adapter, run_cfg, k, seed, arms=ARMS):
    """-> (records, missing_identities, stop_reason). Refuses before any send if the inputs
    differ from the frozen manifest."""
    verify_binding(run_cfg, tasks, rendered, oracles, adapter.settings, seed, k, arms, adapter.transport.name)
    planned = plan([t["task_id"] for t in tasks], k, seed, arms)
    records, stop = [], None
    for ident in planned:
        tid, arm, rep = ident
        env, kept, omitted, store = rendered[tid]
        envelope = env[arm]
        o = SC.arm_oracle(oracles[tid], arm, rendered[tid])
        if "error" in envelope:                                   # out-of-band: no model call
            records.append(make_record(run_cfg, ident, envelope, None, "INVALID",
                                       f"out-of-band: {envelope['error']}", None, adapter.transport))
            continue
        res = adapter.run(ident, envelope, store)
        if res.stop and res.model_calls == 0:                    # nothing attempted: identity stays missing
            stop = res.stop
            break
        cls, detail, _ = SC.classify(res.raw_output, o, error=res.error, truncated=res.truncated)
        status = SC.parse(res.raw_output, o)[0]["status"] if cls != "INVALID" else None
        records.append(make_record(run_cfg, ident, envelope, res, cls, detail, status, adapter.transport))
        if res.stop:
            stop = res.stop
            break
    done = {(r["task_id"], r["arm"], r["repeat"]) for r in records}
    return records, [i for i in planned if i not in done], stop


def summarize(records, oracles, k, arms=ARMS):
    """Per task-arm aggregation and arm totals; unexpected task/arm records are rejected."""
    by = {}
    for r in records:
        if r.get("task_id") not in oracles or r.get("arm") not in arms:
            raise ValueError(f"unexpected record for task/arm {r.get('task_id')}/{r.get('arm')}")
        by.setdefault((r["task_id"], r["arm"]), []).append({"repeat": r["repeat"], "class": r["class"],
                                                            "status": r["status"]})
    aggs = {a: {t: SC.aggregate(by.get((t, a), []), oracles[t], k) for t in oracles} for a in arms}
    called = lambda a: [r for r in records if r["arm"] == a and r["model_calls"]]
    tokens = {a: [r["input_tokens"]["value"] for r in called(a)] for a in arms}
    out_tok = {a: [r["output_tokens"]["value"] for r in called(a)] for a in arms}
    lat = {a: [r["latency_ms"]["value"] for r in called(a)] for a in arms}
    simulated = any(not r["transport_is_real"] for r in records) or not records
    return {"simulated": simulated, "evidence": False if simulated else None,
            "task_arm": {f"{t}/{a}": aggs[a][t] for a in arms for t in oracles},
            "totals": {a: SC.arm_totals(aggs[a], oracles) for a in arms},
            "class_counts": {a: {c: sum(aggs[a][t]["counts"][c] for t in oracles) for c in SC.CLASSES} for a in arms},
            "input_tokens_per_run": tokens,
            "median_input_tokens": {a: SC.median([x for x in tokens[a] if x is not None]) for a in arms},
            "missing_input_tokens": {a: len(oracles) * k - sum(1 for x in tokens[a] if x is not None) for a in arms},
            "total_output_tokens": {a: sum(x for x in out_tok[a] if x is not None) for a in arms},
            "missing_output_tokens": {a: len(oracles) * k - sum(1 for x in out_tok[a] if x is not None) for a in arms},
            "total_latency_ms": {a: sum(x for x in lat[a] if x is not None) for a in arms},
            "model_calls": sum(r["model_calls"] for r in records), "expand_calls": sum(r["expand_calls"] for r in records),
            "cost": "not computed: offline fake transport, no priced route authorized"}


def diagnostic_summary(records, rendered, oracles, arms=ARMS):
    """Prospective secondary diagnostics per arm (descriptive; primary scoring untouched).
    Discloses formatting-only differences: the INVALID-count gap between B and C is reported
    separately as a formatting/validity effect, never as a semantic win."""
    per = {a: [] for a in arms}
    causes = {a: {"provider_or_runtime_failure": 0, "truncated": 0, "malformed_output": 0} for a in arms}
    for r in records:
        o = SC.arm_oracle(oracles[r["task_id"]], r["arm"], rendered[r["task_id"]])
        per[r["arm"]].append(SC.diagnostics(r["raw_output"], o, error=r["error"], truncated=r["truncated"]))
        cause = ("provider_or_runtime_failure" if r["error"] is not None else "truncated" if r["truncated"]
                 else "malformed_output" if r["class"] == "INVALID" else None)
        if cause:
            causes[r["arm"]][cause] += 1
    counts = {a: SC.diagnostic_counts(per[a]) for a in arms}
    inv = {a: counts[a]["valid"].get("false", 0) for a in arms}
    return {"descriptive_only": True, "counts": counts, "invalid_by_observable_cause": causes,
            "invalid_delta_B_minus_C": inv.get("B", 0) - inv.get("C", 0),
            "note": "INVALID differences are reported by observable cause only (provider/runtime failure, truncation, "
                    "malformed output); no semantic or formatting attribution is made without evidence. Semantic fields "
                    "of invalid outputs are unassessable; 'unsupported' is not 'false'."}


def equivalence_report(tasks, rendered):
    return {t["task_id"]: RD.check_equivalence(t, *rendered[t["task_id"]]) for t in tasks}


def stable_json(obj):
    return canonical(obj)
