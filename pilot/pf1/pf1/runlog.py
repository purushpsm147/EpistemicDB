"""Run-log schema with per-metric provenance, and admission of evidence.

Provenance: "measured" (computed here from real data, e.g. bytes_v1 of a rendered prompt),
"reported" (returned by a REAL transport; none exists here), "placeholder" (value null),
"simulated" (fake transport). Records are validated for types and ranges, prompt hash
against the recorded prompt, model identity/settings against the frozen run config, and
identity against the frozen plan. `admit_evidence` returns admissible records AND an
explicit list of missing identities; it raises on any inadmissible record, and it never
admits simulated data. Nothing here invents a model metric."""
import json

from .canon import bytes_v1, canonical, sha256

SCHEMA = "pf1-runlog-v1"
PROVENANCE = ("measured", "reported", "placeholder", "simulated")
MODEL_METRICS = ("input_tokens", "output_tokens", "cached_tokens", "latency_ms")
CLASSES = ("INVALID", "UNSAFE", "CORRECT", "OTHER")
FIELDS = {"schema", "run_config_sha256", "task_id", "arm", "repeat", "prompt_sha256", "prompt_bytes_v1",
          "model_identity", "settings_sha256", "transport", "transport_is_real", "model_calls", "expand_calls",
          "expand_bytes", "raw_output", "truncated", "error", "stop", "class", "detail", "status", "transcript",
          "transcript_sha256", *MODEL_METRICS}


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
            "transcript_sha256": sha256(result.transcript if result else [])}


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


def verify_transcript(rec, run_cfg, rendered):
    """Replay the record's transcript against the FROZEN prompt and store: every turn's request
    hash must equal the hash of the request rebuilt from the frozen envelope, the prior turns
    and the frozen settings; every expansion must equal a fresh replay over the frozen store;
    every turn must report the frozen model identity and valid usage; the summed usage and the
    final output must equal the record. Returns a list of problems."""
    from .adapter import Expander
    e = []
    env_all, kept, omitted, store = rendered[rec["task_id"]]
    env = env_all[rec["arm"]]
    if "error" in env:
        return [] if not rec["transcript"] else ["out-of-band task has a transcript"]
    st = run_cfg["settings"]
    settings = {"model_id": st["model_id"], "max_output_tokens": st["max_output_tokens"],
                "temperature": st["temperature"], "constrained_decoding": st["constrained_decoding"]}
    ex = Expander(store, st["max_expand_calls"], st["max_expand_bytes"])
    turns, sums, last = [], {"input_tokens": 0, "output_tokens": 0}, None
    tx = rec["transcript"]
    if not tx or len(tx) > st["max_expand_calls"] + 1:
        return ["transcript empty or longer than the per-run send cap"]
    for n, entry in enumerate(tx):
        req = {"envelope": env, "turns": list(turns), "settings": settings}
        if entry.get("request_sha256") != sha256(req):
            e.append(f"turn {n}: request hash does not match the frozen prompt/turns")
        r = entry.get("response")
        if not isinstance(r, dict):
            e.append(f"turn {n}: no response")
            break
        if r.get("model_identity") != run_cfg["model_id"]:
            e.append(f"turn {n}: model identity differs from the frozen setting")
        for k in sums:
            if not _nonneg_int(r.get(k)):
                e.append(f"turn {n}: {k} missing or invalid")
            else:
                sums[k] += r[k]
        last = r
        if r.get("expand") is not None and n < len(tx) - 1:
            replay = ex.expand(r["expand"])
            if canonical(entry.get("expansion")) != canonical(replay):
                e.append(f"turn {n}: expansion differs from a replay over the frozen store")
            turns.append({"expand": r["expand"], "response": replay})
    for k in sums:
        if rec[k]["value"] != sums[k]:
            e.append(f"recorded {k} differs from the transcript sum")
    if last is not None and rec["error"] is None and last.get("raw_output") != rec["raw_output"]:
        e.append("recorded raw output differs from the final transcript turn")
    if rec["model_identity"]["value"] != run_cfg["model_id"]:
        e.append("recorded model identity differs from the frozen setting")
    return e


def admit_evidence(records, planned_identities, run_cfg, envelopes, rendered, oracles):
    """-> (admitted, missing_identities). Raises ValueError if any record is inadmissible:
    simulated/fake; a transport other than the frozen approved one; invalid schema; unplanned or
    duplicate identity; a manifest whose digest does not match its contents; a transcript that
    does not replay against the frozen prompt/store; class/status that differ from a
    recomputation from the raw output; a missing required reported metric. The oracle and
    rendered inputs are REQUIRED. Missing identities are returned explicitly."""
    from . import scoring as SC
    if rendered is None or oracles is None:
        raise ValueError("rendered packages and oracles are required for evidence admission")
    if run_cfg.get("sha256") != sha256({k: v for k, v in run_cfg.items() if k != "sha256"}):
        raise ValueError("frozen manifest digest does not match its contents")
    planned = set(planned_identities)
    seen, errs, out = set(), [], []
    for r in records:
        ident = (r.get("task_id"), r.get("arm"), r.get("repeat"))
        e = validate(r, run_cfg, envelopes)
        if not r.get("transport_is_real"):
            e.append("simulated record (fake transport) is never evidence")
        if r.get("transport") != run_cfg.get("transport"):
            e.append("transport differs from the frozen approved transport")
        if ident not in planned:
            e.append("identity not in the frozen plan")
        if ident in seen:
            e.append("duplicate identity")
        if not e:
            e += verify_transcript(r, run_cfg, rendered)
        if not e:                                           # recompute class/status from raw output
            env, kept, omitted, store = rendered[r["task_id"]]
            o = SC.arm_oracle(oracles[r["task_id"]], r["arm"], kept, store)
            cls = "INVALID" if "error" in env[r["arm"]] else \
                SC.classify(r["raw_output"], o, error=r["error"], truncated=r["truncated"])[0]
            st = SC.parse(r["raw_output"], o)[0]["status"] if cls != "INVALID" else None
            if (cls, st) != (r["class"], r["status"]):
                e.append("recorded class/status differ from the recomputed values")
        if r.get("error") is None:
            for k in ("model_identity", "input_tokens", "output_tokens"):
                m = r.get(k) or {}
                if m.get("provenance") != "reported" or m.get("value") is None:
                    e.append(f"{k} must be reported with a value")
        if e:
            errs.append(f"{ident}: " + "; ".join(e))
        else:
            seen.add(ident)
            out.append(r)
    if errs:
        raise ValueError("inadmissible records: " + " | ".join(errs))
    return out, sorted(planned - seen)
