"""Run-log schema. Every metric carries its provenance so placeholders can never be
mistaken for measurements:

  "measured"     produced by this code from real data (e.g. bytes_v1 of a rendered prompt)
  "reported"     returned by a real model adapter (none exists in this package)
  "placeholder"  not yet available; value must be null
  "simulated"    produced by a test double (scripted responder); NEVER aggregated as evidence

`write_record` refuses records that violate these rules, and `evidence_rows` drops
simulated records, so a toy run cannot be summarized as if it were a pilot result."""
import json
import time

PROVENANCE = ("measured", "reported", "placeholder", "simulated")
MODEL_FIELDS = ("model_identity", "input_tokens", "output_tokens", "cached_tokens", "latency_ms")


def metric(value, provenance):
    if provenance not in PROVENANCE:
        raise ValueError(provenance)
    if provenance == "placeholder" and value is not None:
        raise ValueError("placeholder metrics must have value null")
    return {"value": value, "provenance": provenance}


def new_record(task_id, arm, repeat, prompt_bytes_v1, prompt_sha256):
    return {"schema": "pf1-runlog-v0", "task_id": task_id, "arm": arm, "repeat": repeat,
            "prompt_bytes_v1": metric(prompt_bytes_v1, "measured"),
            "prompt_sha256": prompt_sha256,
            **{k: metric(None, "placeholder") for k in MODEL_FIELDS},
            "expand_calls": [], "raw_output": None, "failure": None, "score": None,
            "responder": "none"}


def attach_response(rec, raw_output, responder, model_metrics=None, failure=None):
    """responder: 'scripted' (test double) or 'model_adapter' (real; not implemented here)."""
    if responder not in ("scripted", "model_adapter"):
        raise ValueError(responder)
    rec = dict(rec, raw_output=raw_output, responder=responder, failure=failure)
    for k, v in (model_metrics or {}).items():
        if k not in MODEL_FIELDS:
            raise ValueError(k)
        rec[k] = metric(v, "simulated" if responder == "scripted" else "reported")
    return rec


def validate(rec):
    errs = []
    for k in ("prompt_bytes_v1", *MODEL_FIELDS):
        m = rec.get(k)
        if not isinstance(m, dict) or m.get("provenance") not in PROVENANCE:
            errs.append(f"{k}: missing provenance")
        elif m["provenance"] == "placeholder" and m["value"] is not None:
            errs.append(f"{k}: placeholder with a value")
        elif m["provenance"] == "reported" and rec.get("responder") != "model_adapter":
            errs.append(f"{k}: 'reported' requires a real model adapter")
    if rec.get("responder") == "scripted":
        for k in MODEL_FIELDS:
            if rec[k]["provenance"] in ("reported", "measured"):
                errs.append(f"{k}: scripted responder cannot produce measured/reported model metrics")
    return errs


def write_record(fh, rec):
    errs = validate(rec)
    if errs:
        raise ValueError("; ".join(errs))
    fh.write(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")


def evidence_rows(records):
    """Only records from a real model adapter may enter an evidence summary."""
    return [r for r in records if r.get("responder") == "model_adapter"]


def now_ms():
    return int(time.monotonic() * 1000)
