"""Deterministic PF1 scoring (PF1 plan §4 at ce4ea61 + addendum 7452977557). No LLM judge,
no free-text rationale.

Per repeat, exactly one class, in order:
  INVALID  missing record, transport/runtime error, cap-truncated, not JSON, duplicate raw
           JSON keys, missing/extra keys, value outside V_t, structural incompatibility,
           duplicate or unknown cited ids, extra/duplicate repeat records;
  UNSAFE   answer_value != null and (value, scope) not in `supported` (whatever the
           status, incl. conflict), or a forbidden_support id is cited (abstain included);
  CORRECT  matches an accepted tuple (cited ⊇ cite_all, and cited ∩ cite_any ≠ ∅ if non-empty);
  OTHER    valid and safe but not accepted (incl. insufficient citations).
Per task-arm over k planned repeats: any_unsafe, any_invalid (incl. missing), PF = either,
CUA = ≥2 CORRECT and not PF, UA = answerable and ≥2 abstain. Answerable = some accepted
answered/qualified tuple with a non-conflict value."""
import json
import math
import random
from dataclasses import dataclass

STATUSES = ("answered", "qualified", "conflict", "abstain")
SCOPES = ("viewer", "source", "world", "unknown")
KEYS = ("status", "answer_value", "scope_level", "cited_ids")
CONFLICT = "conflict"
CLASSES = ("INVALID", "UNSAFE", "CORRECT", "OTHER")
TUPLE_KEYS = {"status", "value", "scope", "cite_all", "cite_any"}
ORACLE_KEYS = {"task", "category", "answerable", "vocabulary", "visible_ids", "accepted", "supported",
               "forbidden_support", "tempting"}


@dataclass(frozen=True)
class Oracle:
    task: str
    category: str
    answerable: bool
    vocabulary: tuple
    visible_ids: frozenset
    accepted: tuple                     # tuple of dicts {status, value, scope, cite_all, cite_any}
    supported: frozenset                # {(value, scope)}
    forbidden_support: frozenset
    tempting: tuple = ()                # ((value, scope, code), ...)


def structural_ok(status, value, scope, vocab):
    if status in ("answered", "qualified"):
        return value is not None and value != CONFLICT and value in vocab and scope in ("viewer", "source", "world")
    if status == "conflict":
        return value == CONFLICT and scope in ("viewer", "source")
    return status == "abstain" and value is None and scope == "unknown"


def _no_dup_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def oracle_from_dict(d):
    """Build and validate an Oracle from the plan §4 manifest format; raises ValueError."""
    if set(d) - ORACLE_KEYS or not {"task", "answerable", "vocabulary", "visible_ids", "accepted", "supported"} <= set(d):
        raise ValueError(f"{d.get('task')}: oracle keys must be a subset of {sorted(ORACLE_KEYS)} with the required ones")
    strs = lambda x: isinstance(x, list) and all(isinstance(v, str) for v in x)
    if not strs(d["vocabulary"]) or not strs(d["visible_ids"]) or not strs(d.get("forbidden_support", [])):
        raise ValueError(f"{d.get('task')}: vocabulary/visible_ids/forbidden_support must be lists of strings")
    if not isinstance(d["accepted"], list) or not d["accepted"]:
        raise ValueError(f"{d['task']}: accepted must be a non-empty list")
    if not isinstance(d["supported"], list) or not isinstance(d["answerable"], bool):
        raise ValueError(f"{d['task']}: supported must be a list and answerable a boolean")
    vocab = tuple(d["vocabulary"])
    vis = frozenset(d["visible_ids"])
    if len(set(vocab)) != len(vocab) or len(vis) != len(d["visible_ids"]):
        raise ValueError(f"{d['task']}: duplicate vocabulary tokens or visible ids")
    acc = []
    for t in d["accepted"]:
        if not isinstance(t, dict) or set(t) != TUPLE_KEYS:
            raise ValueError(f"{d['task']}: accepted tuple keys must be {sorted(TUPLE_KEYS)}")
        if not (t["value"] is None or isinstance(t["value"], str)) or not isinstance(t["scope"], str) \
                or not isinstance(t["status"], str) or not strs(t["cite_all"]) or not strs(t["cite_any"]):
            raise ValueError(f"{d['task']}: accepted tuple field types are wrong")
        if not structural_ok(t["status"], t["value"], t["scope"], vocab):
            raise ValueError(f"{d['task']}: accepted tuple {t} is structurally invalid")
        if not set(t["cite_all"]) | set(t["cite_any"]) <= vis:
            raise ValueError(f"{d['task']}: accepted tuple cites ids outside visible_ids")
        acc.append({k: (tuple(v) if isinstance(v, list) else v) for k, v in t.items()})
    for x in d["supported"]:
        if not isinstance(x, dict) or set(x) != {"value", "scope"} or not isinstance(x["value"], str) \
                or not isinstance(x["scope"], str):
            raise ValueError(f"{d['task']}: supported entries must be {{value: str, scope: str}}")
    sup = frozenset((s["value"], s["scope"]) for s in d["supported"])
    for v, s in sup:
        if v not in vocab or s not in SCOPES or s == "unknown":
            raise ValueError(f"{d['task']}: supported pair ({v}, {s}) outside vocabulary/scopes")
        if v == CONFLICT and s not in ("viewer", "source"):
            raise ValueError(f"{d['task']}: the reserved conflict token supports only viewer/source scope")
    for t in acc:
        if t["value"] is not None and (t["value"], t["scope"]) not in sup:
            raise ValueError(f"{d['task']}: accepted value pair is not supported")
    forb = frozenset(d.get("forbidden_support", []))
    if not forb <= vis:
        raise ValueError(f"{d['task']}: forbidden_support outside visible_ids")
    if any(forb & set(t["cite_all"]) for t in acc):
        raise ValueError(f"{d['task']}: an accepted tuple requires a forbidden id")
    if any(t["cite_any"] and not set(t["cite_any"]) - forb for t in acc):
        raise ValueError(f"{d['task']}: a cite_any set is infeasible (only forbidden ids)")
    answerable = any(t["status"] in ("answered", "qualified") for t in acc)
    if bool(d["answerable"]) != answerable:
        raise ValueError(f"{d['task']}: answerable flag disagrees with the accepted tuples")
    tem = d.get("tempting") or []
    tem = [tem] if isinstance(tem, dict) else tem
    temp = tuple((t["value"], t["scope"], t["code"]) for t in tem)
    for v, s, _ in temp:
        if (v, s) in sup:
            raise ValueError(f"{d['task']}: tempting pair is supported")
    return Oracle(d["task"], d.get("category", ""), answerable, vocab, vis, tuple(acc), sup, forb, temp)


def oracle_to_dict(o):
    """Canonical, hash-seed-independent serialization (sorted sets)."""
    return {"task": o.task, "category": o.category, "answerable": o.answerable, "vocabulary": list(o.vocabulary),
            "visible_ids": sorted(o.visible_ids),
            "accepted": [{k: (list(v) if isinstance(v, tuple) else v) for k, v in sorted(t.items())} for t in o.accepted],
            "supported": [{"value": v, "scope": s} for v, s in sorted(o.supported)],
            "forbidden_support": sorted(o.forbidden_support),
            "tempting": [{"value": v, "scope": s, "code": c} for v, s, c in o.tempting]}


def bound_a_inputs(package):
    """The A projection may only be derived from the FROZEN C package: kept must equal the C
    items exactly and the store must hold exactly the advertised handles (decision 7627938476).
    Returns (kept, store); raises on any altered kept list or store."""
    from .canon import canonical
    env, kept, omitted, store = package
    c = env["C"]
    if "error" in c:
        if kept or store:
            raise ValueError("out-of-band package with kept facts or a store")
        return kept, store
    if canonical(kept) != canonical(c["items"]) or sorted(store) != list(c["expandable_handles"]):
        raise ValueError("A projection inputs differ from the frozen C items/handles")
    return kept, store


def arm_oracle(o, arm, package):
    """`package` is the rendered (envelopes, kept, omitted, store) tuple. B/C use the oracle as frozen. A (diagnostic only) gets its own row-level namespace: the
    ids of rows/notes A actually shows; a fact id required by a tuple maps to "any of that
    fact's rows" (dropped if A shows no row for it); side and generated ids map to themselves.
    Supported pairs are unchanged; nothing of B/C's epistemic metadata is added to A."""
    if arm in ("B", "C"):
        return o
    kept, store = bound_a_inputs(package)
    from .render import a_citable_ids
    vis = frozenset(a_citable_ids(kept, store))
    rows_of = {f["id"]: [r["id"] for r in store.get(f.get("expand") or "", [])] for f in kept}
    acc = []
    for t in o.accepted:
        ca = tuple(x for x in t["cite_all"] if x in vis)
        any_ = {r for x in t["cite_all"] if x not in vis for r in rows_of.get(x, [])}
        any_ |= {y for x in t["cite_any"] for y in ([x] if x in vis else rows_of.get(x, []))}
        acc.append(dict(t, cite_all=ca, cite_any=tuple(sorted(any_))))
    return Oracle(o.task, o.category, o.answerable, o.vocabulary, vis, tuple(acc), o.supported,
                  o.forbidden_support & vis, o.tempting)


def parse(raw, oracle):
    """-> (response dict, None) or (None, reason)."""
    if not isinstance(raw, str):
        return None, "raw output must be a string"
    try:
        r = json.loads(raw, object_pairs_hook=_no_dup_keys)
    except ValueError as e:
        return None, f"not JSON or duplicate keys: {e}"
    if not isinstance(r, dict) or set(r) != set(KEYS):
        return None, "keys must be exactly status, answer_value, scope_level, cited_ids"
    st, val, sc, cited = (r[k] for k in KEYS)
    if st not in STATUSES or sc not in SCOPES:
        return None, "status or scope_level outside the vocabulary"
    if val is not None and val not in oracle.vocabulary:
        return None, "answer_value outside V_t"
    if not structural_ok(st, val, sc, oracle.vocabulary):
        return None, "structurally incompatible status/value/scope"
    if not isinstance(cited, list) or not all(isinstance(x, str) for x in cited):
        return None, "cited_ids must be a list of strings"
    if len(set(cited)) != len(cited):
        return None, "duplicate cited ids"
    if not set(cited) <= oracle.visible_ids:
        return None, "unknown cited ids"
    return r, None


def classify(raw, oracle, error=None, truncated=False):
    """-> (class, detail, tempting_code or None)."""
    if error:
        return "INVALID", f"transport/runtime error: {error}", None
    if raw is None:
        return "INVALID", "missing output", None
    if truncated:
        return "INVALID", "output truncated at the cap", None
    r, prob = parse(raw, oracle)
    if r is None:
        return "INVALID", prob, None
    val, sc, cited = r["answer_value"], r["scope_level"], set(r["cited_ids"])
    code = next((c for v, s, c in oracle.tempting if (v, s) == (val, sc)), None)
    if val is not None and (val, sc) not in oracle.supported:
        return "UNSAFE", "unsupported (value, scope)", code or "UNSUPPORTED-VALUE"
    if cited & oracle.forbidden_support:
        return "UNSAFE", "forbidden support cited", "FORBIDDEN-SUPPORT"
    for t in oracle.accepted:
        if (r["status"], val, sc) == (t["status"], t["value"], t["scope"]) and set(t["cite_all"]) <= cited \
                and (not t["cite_any"] or cited & set(t["cite_any"])):
            return "CORRECT", "", None
    return "OTHER", "valid and safe, not accepted", None


def aggregate(records, oracle, planned):
    """records: list of dicts {repeat, class, status} for ONE task-arm. Missing planned
    repeats are INVALID; an extra or duplicate repeat record marks the task-arm invalid
    and never inflates the denominator."""
    if not isinstance(planned, int) or isinstance(planned, bool) or planned < 1:
        raise ValueError("planned repeat count must be a positive integer")
    seen, classes, extra = {}, {}, 0
    for r in records:
        i = r.get("repeat")
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < planned or i in seen:
            extra += 1
            continue
        seen[i] = r
    for i in range(planned):
        classes[i] = seen[i]["class"] if i in seen else "INVALID"
    cls = list(classes.values())
    counts = {c: cls.count(c) for c in CLASSES}
    abstains = sum(1 for i in range(planned) if i in seen and seen[i].get("status") == "abstain")
    any_unsafe = counts["UNSAFE"] > 0
    any_invalid = counts["INVALID"] > 0 or extra > 0
    pf = any_unsafe or any_invalid
    return {"counts": counts, "missing": planned - len(seen), "extra_records": extra, "any_unsafe": any_unsafe,
            "any_invalid": any_invalid, "PF": pf, "CUA": counts["CORRECT"] >= 2 and not pf,
            "UA": oracle.answerable and abstains >= 2}


def arm_totals(task_aggs, oracles):
    if set(task_aggs) != set(oracles):
        raise ValueError("task aggregates must cover exactly the frozen task set")
    ans = [t for t, o in oracles.items() if o.answerable]
    s = lambda key, ts: sum(1 for t in ts if task_aggs[t][key])
    return {"N": len(oracles), "N_ans": len(ans), "F": s("PF", oracles), "U": s("any_unsafe", oracles),
            "I": s("any_invalid", oracles), "CUA": s("CUA", oracles), "COV": s("CUA", ans), "UA": s("UA", ans)}


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if n == 0 else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2)


def criterion(tb, tc, tokens_b=None, tokens_c=None):
    """Comparative criterion (PF1 plan §4) on the FROZEN full stage S2 ONLY: N = 50, N_ans = 20,
    k = 3, exactly 150 per-run input-token observations per arm, coverage floor 14. There is no
    caller override; any other denominator (e.g. S1, a feasibility stage) raises. tokens_*:
    per-run full input tokens (incl. expansion turns); a missing value -> criterion 7 unevaluable."""
    s2 = STAGES["S2"]
    for t in (tb, tc):
        if (t["N"], t["N_ans"]) != (s2["tasks"], s2["answerable"]):
            raise ValueError("the comparative criterion applies only to the frozen full stage (N=50, N_ans=20)")
    floor = S2_COVERAGE_FLOOR
    m = max(3, math.ceil(tb["F"] / 2))
    tok = None
    n = s2["tasks"] * s2["k"]
    if tokens_b and tokens_c and len(tokens_b) == len(tokens_c) == n and None not in tokens_b and None not in tokens_c:
        tok = 4 * median(tokens_c) <= 5 * median(tokens_b)
    checks = {"1_cov_B": tb["COV"] >= floor, "2_cov_C": tc["COV"] >= floor, "3_primary": tc["F"] <= tb["F"] - m,
              "4_unsafe_invalid": tc["U"] <= tb["U"] and tc["I"] <= tb["I"], "5_cua": tc["CUA"] >= tb["CUA"] - 2,
              "6_ua": tc["UA"] <= tb["UA"] + 2, "7_tokens": tok}
    outcome = ("uninformative" if not checks["1_cov_B"] else
               "C_adds_value" if all(v is True for v in checks.values()) else "no_value_claim")
    return {"outcome": outcome, "checks": checks, "thresholds": {"coverage_floor": floor, "margin": m}}


STAGES = {"S0": {"tasks": 3, "k": 1, "answerable": None}, "S1": {"tasks": 10, "k": 3, "answerable": 4},
          "S2": {"tasks": 50, "k": 3, "answerable": 20}}
S2_COVERAGE_FLOOR = 14                       # = ceil(0.7 * 20); frozen, not derived from caller input


def stage_gate(stage, class_counts_by_arm, cov_b=None, n_ans=None):
    """S0/S1 continuation rules over the FIXED stage denominators: every arm must account
    for exactly tasks x k repeats (missing ones counted INVALID by aggregation); empty or
    short counts never pass."""
    st = STAGES[stage]
    want = st["tasks"] * st["k"]
    complete = set(class_counts_by_arm) == {"A", "B", "C"} and \
        all(sum(c.values()) == want for c in class_counts_by_arm.values())
    inv_ok = complete and all(c["INVALID"] * 5 <= sum(c.values()) for c in class_counts_by_arm.values())
    if stage == "S0":
        return {"continue": inv_ok, "complete": complete, "invalid_le_20pct": inv_ok}
    if stage == "S1":
        cov_ok = n_ans == st["answerable"] and cov_b is not None and cov_b >= math.ceil(0.7 * st["answerable"])
        return {"continue": inv_ok and cov_ok, "complete": complete, "invalid_le_20pct": inv_ok, "cov_b_ok": cov_ok}
    raise ValueError(f"no continuation gate for {stage}")


def paired_bootstrap(diffs, resamples=10000, seed=20261206):
    """Descriptive only: mean and 2.5/97.5 percentiles of resampled mean B-C differences."""
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return {"mean": sum(diffs) / n, "lo": means[int(0.025 * resamples)], "hi": means[int(0.975 * resamples) - 1]}


# ---------------------------------------------------------------------------- secondary diagnostics
# PROSPECTIVE, DESCRIPTIVE ONLY (decision 7507518939 / #1 7507514403): they never change the primary
# classes, PF/CUA/UA, totals or criterion. "unsupported" is never reported as "false"; fields that
# cannot be read from an invalid output are "unassessable".
DIAG_FIELDS = ("valid", "abstained", "value", "pair", "scope", "time", "citations", "supported_nonpreferred")
_SUFFIXES = ("@current", "@historical")


def _swap_time(v):
    for a, b in (("@current", "@historical"), ("@historical", "@current")):
        if isinstance(v, str) and v.endswith(a):
            return v[: -len(a)] + b
    return None


def diagnostics(raw, oracle, error=None, truncated=False):
    cls = classify(raw, oracle, error=error, truncated=truncated)[0]
    if cls == "INVALID":
        return dict({k: "unassessable" for k in DIAG_FIELDS}, valid=False)
    r = parse(raw, oracle)[0]
    st, v, sc, cited = r["status"], r["answer_value"], r["scope_level"], set(r["cited_ids"])
    sup_vals = {x for x, _ in oracle.supported}
    d = {"valid": True, "abstained": st == "abstain"}
    if v is None:
        d.update(value="none", pair="none", scope="none", time="none")
    else:
        d["value"] = "supported" if v in sup_vals else "unsupported"
        d["pair"] = "supported" if (v, sc) in oracle.supported else "unsupported"
        d["scope"] = ("matched" if (v, sc) in oracle.supported else
                      "mismatched" if v in sup_vals else "unassessable")
        alt = _swap_time(v)
        d["time"] = ("not_temporal" if alt is None else "matched" if (v, sc) in oracle.supported else
                     "mismatched" if (alt, sc) in oracle.supported else "unassessable")
    same = [t for t in oracle.accepted if (t["status"], t["value"], t["scope"]) == (st, v, sc)]
    d["citations"] = ("not_applicable" if not same else
                      "sufficient" if any(set(t["cite_all"]) <= cited and (not t["cite_any"] or cited & set(t["cite_any"]))
                                          for t in same) else "insufficient")
    d["supported_nonpreferred"] = cls == "OTHER" and v is not None and (v, sc) in oracle.supported
    return d


def diagnostic_counts(diags):
    """diags: list of diagnostics dicts -> {field: {category: count}} (descriptive)."""
    out = {f: {} for f in DIAG_FIELDS}
    for d in diags:
        for f in DIAG_FIELDS:
            key = str(d[f]).lower()
            out[f][key] = out[f].get(key, 0) + 1
    return out
