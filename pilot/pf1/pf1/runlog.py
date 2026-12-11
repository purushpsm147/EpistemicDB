"""Run-log schema with per-metric provenance, and admission of evidence.

Provenance: "measured" (computed here from real data, e.g. bytes_v1 of a rendered prompt),
"reported" (returned by a REAL transport; none exists here), "placeholder" (value null),
"simulated" (fake transport). Records are validated for types and ranges, prompt hash
against the recorded prompt, model identity/settings against the frozen run config, and
identity against the frozen plan. `admit_evidence` binds its inputs to the complete frozen
manifest, replays every transcript without trusting the record's outcome fields, raises on
any integrity failure, quarantines honest failed/incomplete runs, returns missing identities
and resource accounting explicitly, and never admits simulated data. Nothing here invents a model metric."""
import json

from .canon import bytes_v1, canonical, sha256

SCHEMA = "pf1-runlog-v1"
PROVENANCE = ("measured", "reported", "placeholder", "simulated")
MODEL_METRICS = ("input_tokens", "output_tokens", "cached_tokens", "latency_ms")
CLASSES = ("INVALID", "UNSAFE", "CORRECT", "OTHER")
FIELDS = {"schema", "run_config_sha256", "task_id", "arm", "repeat", "prompt_sha256", "prompt_bytes_v1",
          "model_identity", "settings_sha256", "transport", "transport_is_real", "model_calls", "expand_calls",
          "expand_bytes", "raw_output", "truncated", "error", "stop", "class", "detail", "status", "transcript",
          "transcript_sha256", "usage_accounting", *MODEL_METRICS}
ACCOUNTING_KEYS = ("known_input_tokens", "known_output_tokens", "known_cached_tokens", "attempts_cached_unreported",
                   "attempts_unknown_usage", "reserved_charge_unknown_usage")


def metric(value, provenance):
    if provenance not in PROVENANCE:
        raise ValueError(provenance)
    if provenance == "placeholder" and value is not None:
        raise ValueError("placeholder metrics must have value null")
    return {"value": value, "provenance": provenance}


def _nonneg_int(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def make_record(run_cfg, identity, envelope, result, cls, detail, status, transport):
    real = bool(transport.is_real)
    prov = "reported" if real else "simulated"
    m = lambda v: metric(v, prov) if v is not None else metric(None, "placeholder")
    return {"schema": SCHEMA, "run_config_sha256": run_cfg["sha256"], "task_id": identity[0], "arm": identity[1],
            "repeat": identity[2], "prompt_sha256": sha256(envelope), "prompt_bytes_v1": metric(bytes_v1(envelope), "measured"),
            "model_identity": m(result.model_identity) if result else metric(None, "placeholder"),
            "settings_sha256": run_cfg["settings_sha256"], "transport": transport.name, "transport_is_real": real,
            "model_calls": result.model_calls if result else 0, "expand_calls": result.expand_calls if result else 0,
            "expand_bytes": result.expand_bytes if result else 0,
            "input_tokens": m(result.input_tokens) if result else metric(None, "placeholder"),
            "output_tokens": m(result.output_tokens) if result else metric(None, "placeholder"),
            "cached_tokens": m(result.cached_tokens) if result else metric(None, "placeholder"),
            "latency_ms": metric(result.latency_ms, "measured") if result else metric(None, "placeholder"),
            "raw_output": result.raw_output if result else None, "truncated": bool(result and result.truncated),
            "error": (result.error if result else None), "stop": (result.stop if result else None),
            "class": cls, "detail": detail, "status": status,
            "transcript": result.transcript if result else [],
            "transcript_sha256": sha256(result.transcript if result else []),
            "usage_accounting": dict(result.usage_accounting) if result else {k: 0 for k in ACCOUNTING_KEYS}}


def validate(rec, run_cfg=None, envelopes=None):
    """Type/range/consistency checks; returns a list of problems."""
    e = []
    if not isinstance(rec, dict) or set(rec) != FIELDS:
        return ["record fields differ from the schema"]
    if rec["schema"] != SCHEMA:
        e.append("schema version")
    if rec["class"] not in CLASSES:
        e.append("class outside vocabulary")
    for k in ("model_calls", "expand_calls", "expand_bytes", "repeat"):
        if not _nonneg_int(rec[k]):
            e.append(f"{k} must be a non-negative integer")
    for k in ("prompt_bytes_v1", "model_identity", *MODEL_METRICS):
        m = rec[k]
        if not isinstance(m, dict) or set(m) != {"value", "provenance"} or m["provenance"] not in PROVENANCE:
            e.append(f"{k}: malformed metric")
            continue
        if m["provenance"] == "placeholder" and m["value"] is not None:
            e.append(f"{k}: placeholder with a value")
        if m["provenance"] == "reported" and not rec["transport_is_real"]:
            e.append(f"{k}: 'reported' requires a real transport")
        if m["provenance"] == "simulated" and rec["transport_is_real"]:
            e.append(f"{k}: 'simulated' on a real transport")
        if k != "model_identity" and m["value"] is not None and not _nonneg_int(m["value"]):
            e.append(f"{k}: value must be a non-negative integer")
    ua = rec["usage_accounting"]
    if not isinstance(ua, dict) or set(ua) != set(ACCOUNTING_KEYS) or not all(_nonneg_int(ua[k]) for k in ACCOUNTING_KEYS):
        e.append("usage_accounting malformed")
    if not isinstance(rec["transcript"], list) or sha256(rec["transcript"]) != rec["transcript_sha256"]:
        e.append("transcript hash mismatch")
    elif rec["model_calls"] != len(rec["transcript"]):
        e.append("attempted calls differ from the transcript length")
    if rec["error"] is None and rec["raw_output"] is None and rec["class"] != "INVALID":
        e.append("no output and no error, yet not INVALID")
    if rec["error"] is not None and rec["class"] != "INVALID":
        e.append("error recorded but class is not INVALID")
    if run_cfg is not None:
        if rec["run_config_sha256"] != run_cfg["sha256"] or rec["settings_sha256"] != run_cfg["settings_sha256"]:
            e.append("run config / settings hash differs from the frozen run")
        mid = rec["model_identity"]["value"]
        if mid is not None and mid != run_cfg["model_id"]:
            e.append("model identity differs from the frozen setting")
    if envelopes is not None:
        env = envelopes.get((rec["task_id"], rec["arm"]))
        if env is None or sha256(env) != rec["prompt_sha256"]:
            e.append("prompt hash does not match the frozen prompt")
    return e


def write_jsonl(path, records):
    with open(path, "w") as fh:
        for r in records:
            fh.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")


TURN_LIMIT = "turn limit exceeded: expansion requested on the final allowed send"
USAGE_FAIL = "missing or invalid usage report"
OVERRUN = "usage overran the reservation"
RESPONSE_KEYS = {"expand", "raw_output", "truncated", "model_identity", "input_tokens", "output_tokens",
                 "cached_tokens", "error"}
FAKE_TRANSPORTS = ("fake",)                      # names (and prefixes) that are never evidence


def _is_fake_name(name):
    return not isinstance(name, str) or not name or any(name == f or name.startswith(f) for f in FAKE_TRANSPORTS)


def replay(rec, run_cfg, rendered):
    """Re-execute the adapter's control flow over the record's transcript against the FROZEN prompt,
    store and settings, WITHOUT trusting any of the record's outcome fields. Returns
    (expected, problems) where expected holds the error, stop, raw_output, truncated, usage sums
    (input, output, cached; None where the adapter yields None), expansion calls and bytes, and
    model calls that the adapter would have recorded for this transcript."""
    from .adapter import Expander, pinned_input_bound
    p = []
    env_all, kept, omitted, store = rendered[rec["task_id"]]
    env = env_all[rec["arm"]]
    tx = rec["transcript"]
    exp = {"error": None, "stop": None, "raw_output": None, "truncated": False, "model_calls": len(tx),
           "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "expand_calls": 0, "expand_bytes": 0,
           "model_identity": None, "usage_accounting": {k: 0 for k in ACCOUNTING_KEYS}}
    acc = exp["usage_accounting"]
    if "error" in env:
        if tx:
            p.append("out-of-band task has a transcript")
        return dict(exp, input_tokens=None, output_tokens=None, cached_tokens=None), p
    st = run_cfg["settings"]
    settings = {"model_id": st["model_id"], "max_output_tokens": st["max_output_tokens"],
                "temperature": st["temperature"], "constrained_decoding": st["constrained_decoding"]}
    last_send = st["max_expand_calls"]
    ex = Expander(store, st["max_expand_calls"], st["max_expand_bytes"])
    if len(tx) > last_send + 1:
        return exp, ["transcript longer than the per-run send cap"]
    if not tx:                                    # a reservation failure before the first send
        return dict(exp, error="cap reached", stop="cap reached"), p
    turns, terminal = [], None
    for n, entry in enumerate(tx):
        final_entry = n == len(tx) - 1
        if not isinstance(entry, dict):
            p.append(f"turn {n}: malformed entry")
            break
        req = {"envelope": env, "turns": list(turns), "settings": settings}
        if entry.get("request_sha256") != sha256(req):
            p.append(f"turn {n}: request hash does not match the frozen prompt/turns")
        bound = pinned_input_bound(req)
        need = bound + st["max_output_tokens"]
        if entry.get("reservation") != {"input_bound": bound, "charge": need}:
            p.append(f"turn {n}: reservation differs from the pinned estimator")
        if "exception" in entry:
            acc["attempts_unknown_usage"] += 1
            acc["reserved_charge_unknown_usage"] += need
            if set(entry) != {"request_sha256", "reservation", "exception"} or not isinstance(entry["exception"], str):
                p.append(f"turn {n}: malformed exception entry")
            name = entry.get("exception", "").split(":", 1)[0]
            terminal = ("error", f"transport exception: {name}", True)
            exp.update(input_tokens=None, output_tokens=None, cached_tokens=None)
            if not final_entry:
                p.append(f"turn {n}: entries after a transport exception")
            break
        r = entry.get("response")
        allowed = {"request_sha256", "reservation", "response"} | \
            ({"expansion"} if isinstance(r, dict) and r.get("expand") else set())
        if not isinstance(r, dict) or set(r) != RESPONSE_KEYS or not set(entry) <= allowed:
            p.append(f"turn {n}: response/entry fields differ from the adapter's")
            break
        if r["model_identity"] != run_cfg["model_id"]:
            p.append(f"turn {n}: model identity differs from the frozen setting")
        exp["model_identity"] = r["model_identity"]
        if not (_nonneg_int(r["input_tokens"]) and _nonneg_int(r["output_tokens"])
                and (r["cached_tokens"] is None or _nonneg_int(r["cached_tokens"]))):
            terminal = ("error", USAGE_FAIL, True)
            acc["attempts_unknown_usage"] += 1
            acc["reserved_charge_unknown_usage"] += need
            exp.update(input_tokens=None, output_tokens=None, cached_tokens=None)
            if not final_entry:
                p.append(f"turn {n}: entries after an invalid usage report")
            break
        acc["known_input_tokens"] += r["input_tokens"]
        acc["known_output_tokens"] += r["output_tokens"]
        if r["cached_tokens"] is None:
            acc["attempts_cached_unreported"] += 1
        else:
            acc["known_cached_tokens"] += r["cached_tokens"]
        exp["input_tokens"] += r["input_tokens"]
        exp["output_tokens"] += r["output_tokens"]
        exp["cached_tokens"] = None if exp["cached_tokens"] is None or r["cached_tokens"] is None \
            else exp["cached_tokens"] + r["cached_tokens"]
        if r["input_tokens"] > bound or r["output_tokens"] > st["max_output_tokens"]:
            terminal = ("error", OVERRUN, True)
        elif r["error"]:
            terminal = ("error", r["error"], False)
        elif r["truncated"]:                      # truncated output is terminal; an expansion in it is not dispatched
            terminal = ("final", r, False)
        elif r["expand"] is not None and n == last_send:
            terminal = ("error", TURN_LIMIT, False)
        elif r["expand"] is not None:
            served = ex.expand(r["expand"])
            if canonical(entry.get("expansion")) != canonical(served):
                p.append(f"turn {n}: expansion differs from a replay over the frozen store")
            turns.append({"expand": r["expand"], "response": served})
            if final_entry:                       # the next reservation must have failed
                terminal = ("cap", None, True)
            continue
        else:
            terminal = ("final", r, False)
        if not final_entry:
            p.append(f"turn {n}: entries after a terminal turn")
        break
    exp["expand_calls"], exp["expand_bytes"] = ex.calls, ex.bytes
    if terminal is None:
        p.append("transcript has no terminal turn")
    elif terminal[0] == "final":
        exp.update(raw_output=terminal[1]["raw_output"], truncated=bool(terminal[1]["truncated"]))
    elif terminal[0] == "cap":
        exp.update(error="cap reached", stop="cap reached")
    else:
        exp["error"] = terminal[1]
        exp["stop"] = terminal[1] if terminal[2] else None
    return exp, p


def verify_transcript(rec, run_cfg, rendered):
    """Every outcome field of the record (error, stop, raw output, truncation, model calls, usage
    including cached tokens, expansion calls and bytes, model identity) must equal the replay
    of its transcript; nothing the record asserts is trusted. Returns a list of problems."""
    exp, p = replay(rec, run_cfg, rendered)
    if p:
        return p
    for k in ("raw_output", "truncated", "model_calls", "expand_calls", "expand_bytes", "usage_accounting"):
        if rec[k] != exp[k]:
            p.append(f"recorded {k} differs from the transcript replay")
    for k in ("error", "stop"):
        want, got = exp[k], rec[k]
        if want == "cap reached":                 # adapter message carries the cap detail
            if not (isinstance(got, str) and got.startswith("cap reached: ")):
                p.append(f"recorded {k} differs from the transcript replay")
        elif got != want:
            p.append(f"recorded {k} differs from the transcript replay")
    for k in ("input_tokens", "output_tokens", "cached_tokens"):
        if rec[k]["value"] != exp[k]:
            p.append(f"recorded {k} differs from the transcript sum")
    if rec["model_identity"]["value"] != exp["model_identity"]:
        p.append("recorded model identity differs from the transcript replay")
    return p


def resources(records):
    """Stage resource totals over ALL records (admitted and quarantined), from the per-attempt
    accounting: known usage is kept even when a later attempt failed; attempts without usage
    are counted and charged at their reservation separately. Accepts any iterable (single pass)."""
    tot = {"records": 0, "model_calls": 0, "expand_calls": 0, "expand_bytes": 0, **{k: 0 for k in ACCOUNTING_KEYS}}
    for r in records:
        tot["records"] += 1
        for k in ("model_calls", "expand_calls", "expand_bytes"):
            tot[k] += r[k]
        for k in ACCOUNTING_KEYS:
            tot[k] += r["usage_accounting"][k]
    tot["conservative_token_charge"] = tot["known_input_tokens"] + tot["known_output_tokens"] + \
        tot["reserved_charge_unknown_usage"]
    return tot


def admit_evidence(records, run_cfg, tasks, rendered, oracles, approved_runtime):
    """-> {"admitted", "quarantined": {identity: reason}, "missing", "resources"}.

    Binding (raises before looking at any record): the manifest digest must match its contents;
    the caller's tasks, rendered prompts AND stores, oracles, task order, seed, k, arms, settings
    and harness source must re-derive the COMPLETE frozen manifest (orchestrator.verify_binding,
    which recomputes the plan, prompts_sha256, stores_sha256 and oracles_sha256); and a separately
    supplied approved runtime {transport, model_id, approval} must name the manifest's transport
    and model. A fake transport (by name or prefix) is never evidence, in the manifest, the
    runtime or a record, whatever its other labels.

    Records: schema/type errors, a non-real transport, an unplanned or duplicate identity, a
    transcript whose replay differs from any recorded outcome field, or class/status that differ
    from a recomputation are INTEGRITY failures and raise. A record that replays honestly but
    ended in an error, a stop or without reported usage is QUARANTINED: never evidence, kept with
    its reason, its identity counted as missing, and its resources counted. The identities to
    expect come only from the recomputed frozen plan."""
    from . import scoring as SC
    from .adapter import Settings
    from .orchestrator import plan, verify_binding
    records = list(records)                       # a single materialization: iterators give the same totals
    if not isinstance(approved_runtime, dict) or set(approved_runtime) != {"transport", "model_id", "approval"} \
            or not isinstance(approved_runtime["approval"], str) or not approved_runtime["approval"]:
        raise ValueError("a separately approved runtime {transport, model_id, approval} is required")
    if _is_fake_name(run_cfg.get("transport")) or _is_fake_name(approved_runtime["transport"]):
        raise ValueError("a fake transport is never evidence")
    if (approved_runtime["transport"], approved_runtime["model_id"]) != (run_cfg.get("transport"), run_cfg.get("model_id")):
        raise ValueError("approved runtime differs from the frozen manifest's transport/model")
    try:
        settings = Settings(**run_cfg["settings"])
        arms = tuple(run_cfg["arms"])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"frozen manifest settings malformed: {e}")
    verify_binding(run_cfg, tasks, rendered, oracles, settings, run_cfg["seed"], run_cfg["k"], arms, run_cfg["transport"])
    planned = plan(run_cfg["task_order"], run_cfg["k"], run_cfg["seed"], arms)
    envelopes = {(tid, a): r[0][a] for tid, r in rendered.items() for a in arms}
    planned_set = set(planned)
    seen, errs, admitted, quarantined = set(), [], [], {}
    for r in records:
        ident = (r.get("task_id"), r.get("arm"), r.get("repeat")) if isinstance(r, dict) else None
        e = validate(r, run_cfg, envelopes) if isinstance(r, dict) else ["record is not an object"]
        if not e:
            if not r["transport_is_real"] or _is_fake_name(r["transport"]):
                e.append("simulated record (fake transport) is never evidence")
            if r["transport"] != run_cfg["transport"]:
                e.append("transport differs from the frozen approved transport")
            if ident not in planned_set:
                e.append("identity not in the frozen plan")
            if ident in seen:
                e.append("duplicate identity")
        if not e:
            e += verify_transcript(r, run_cfg, rendered)
        if not e:
            env, kept, omitted, store = rendered[r["task_id"]]
            o = SC.arm_oracle(oracles[r["task_id"]], r["arm"], rendered[r["task_id"]])
            cls = "INVALID" if "error" in env[r["arm"]] else \
                SC.classify(r["raw_output"], o, error=r["error"], truncated=r["truncated"])[0]
            st = SC.parse(r["raw_output"], o)[0]["status"] if cls != "INVALID" else None
            if (cls, st) != (r["class"], r["status"]):
                e.append("recorded class/status differ from the recomputed values")
        if e:
            errs.append(f"{ident}: " + "; ".join(e))
            continue
        seen.add(ident)
        reasons = []
        if r["error"] is not None or r["stop"] is not None:
            reasons.append(f"failed run: {r['error'] or r['stop']}")
        for k in ("model_identity", "input_tokens", "output_tokens"):
            if r[k]["provenance"] != "reported" or r[k]["value"] is None:
                reasons.append(f"{k} not reported")
        if reasons:
            quarantined[ident] = "; ".join(reasons)
        else:
            admitted.append(r)
    if errs:
        raise ValueError("inadmissible records: " + " | ".join(errs))
    done = {(r["task_id"], r["arm"], r["repeat"]) for r in admitted}
    return {"admitted": admitted, "quarantined": quarantined,
            "missing": [i for i in planned if i not in done],
            "resources": resources(records)}
