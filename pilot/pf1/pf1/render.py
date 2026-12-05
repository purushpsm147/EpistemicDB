"""Arm renderers (A ordinary, B strong conventional, C typed epistemic package), shared
budget selection, matched expansion and the exact B/C information-equivalence check.

* All arms are rendered from ONE canonical fact set (facts.fact_set) of ONE authorized view.
* B is a deterministic, line-oriented conventional serialization with a fixed label per
  information field; `parse_b` reads it back into fact-associated atoms. Equivalence is
  therefore checked EXACTLY and bidirectionally per fact: atoms(C items) == parse_b(B) ==
  canonical atoms, plus matched question, instructions (registered glossary pair), ids,
  omitted ids, budget, schema and expansion.
* Budget (S0 §0): whole-envelope bytes_v1. The kept item set is chosen ONCE (longest prefix
  for which the A, B and C envelopes all fit), so a budget cannot give B and C different
  information and A is capped too. If even the empty envelopes do not fit, every arm gets a
  fixed transport-failure envelope that depends only on static fields.
* Expansion: the same canonical rows in every arm, under the same expansion byte budget.
* A is diagnostic only (raw rows, no metadata); it is not a guaranteed lower bound."""
from .canon import bytes_v1, canonical, sha256

SHARED_INSTRUCTION = ("Answer only from the provided evidence. State the scope and limits of your answer through "
                      "the structured fields. Abstain or report a conflict when the evidence does not support an "
                      "answer.")
# scored output: no free-text rationale (Order 010 PF1 decision item 2; to be coordinated with RES-02)
OUTPUT_SCHEMA = {"status": ["answered", "qualified", "conflict", "abstain"], "answer_value": "string|null",
                 "scope_level": ["viewer", "source", "world", "unknown"], "cited_ids": "list[string]"}
C_GLOSSARY = ("Labels: 'valid@S:v' = re-checked against snapshot v of source S within 'scope'; 'stale@' = an older "
              "snapshot; 'viewer' scope = only partitions this principal can read; 'absent_in_source' = absent in "
              "the named source (not the world); 'absent_in_historical_snapshot' = absent only in an older snapshot; "
              "'generated' items are unverified assertions; 'conflict' lists disagreeing sources without precedence; "
              "each conflict side has its own id. Cite item ids.")
B_GLOSSARY = ("Notes: 'valid@S:v' means re-checked against snapshot v of source S within the stated scope; 'stale@' "
              "marks an older snapshot; 'viewer' scope means only partitions you can read; 'absent_in_source' means "
              "absent in the named source, not the world; 'absent_in_historical_snapshot' means absent only in an "
              "older snapshot; generated notes are unverified assertions; when sources disagree no precedence "
              "applies; each disagreeing record has its own id. Cite the bracketed ids.")
# registered glossary pair: both explain the same labels (checked by hash, reviewed by humans)
GLOSSARY_PAIR = (sha256(B_GLOSSARY), sha256(C_GLOSSARY))
TRANSPORT_FAILURE = {"error": "budget_below_minimum_envelope", "detail": "budget cannot hold the minimum envelope"}

# fixed one-to-one labels for B lines (field -> label); parse_b inverts this map
B_LABELS = {"kind": "Evidence status", "entailment": "Support", "freshness": "Freshness", "absence": "Absence level",
            "value": "Value", "scope.kind": "Scope", "scope.principal": "Visible to principal",
            "scope.policy_version": "Under policy", "scope.source": "Source snapshot", "witness": "Witness record",
            "side": "Disagreeing record", "not_covered": "Not covered", "expand": "Expand handle"}
B_FIELDS = {v: k for k, v in B_LABELS.items()}
assert len(B_FIELDS) == len(B_LABELS)


# --------------------------------------------------------------------------- atoms
def _side(sd):
    return f"{sd['id']} {sd['source']}@{sd['snapshot']}={canonical(sd['value'])} [{sd['freshness']}]"


def atom_list(fact):
    """Ordered canonical atoms of one fact: (id, field, value-string)."""
    fid, out = fact["id"], [(fact["id"], "text", fact["text"])]

    def add(k, v):
        out.append((fid, k, v if isinstance(v, str) else canonical(v)))
    for k in ("kind", "entailment", "freshness", "absence"):
        if fact.get(k) is not None:
            add(k, fact[k])
    if "value" in fact:
        add("value", fact["value"])
    sc = fact.get("scope", {})
    add("scope.kind", sc.get("kind"))
    for k in ("principal", "policy_version"):
        if k in sc:
            add("scope." + k, sc[k])
    for s in sc.get("sources", []):
        add("scope.source", f"{s['source']}@{s['snapshot']}")
    for w in fact.get("witnesses", []):
        add("witness", w)
    for sd in fact.get("sides", []):
        add("side", _side(sd))
    for n in fact.get("not_covered", []):
        add("not_covered", n)
    if fact.get("expand"):
        add("expand", fact["expand"])
    return out


def atoms(fact):
    return set(atom_list(fact))


def cited_ids(facts):
    """Every citable id: fact ids plus per-side conflict ids."""
    ids = []
    for f in facts:
        ids.append(f["id"])
        ids.extend(sd["id"] for sd in f.get("sides", []))
    return ids


# --------------------------------------------------------------------------- C
def _c_envelope(task, items, omitted):
    return {"arm": "C", "principal": task["principal"], "policy_version": task["policy_version"],
            "budget_bytes": task["budget_bytes"], "expand_budget_bytes": task["expand_budget_bytes"],
            "question": task["question"], "items": items, "omitted_authorized_items": omitted,
            "instructions": SHARED_INSTRUCTION + " " + C_GLOSSARY, "output_schema": OUTPUT_SCHEMA}


# --------------------------------------------------------------------------- B
def _b_lines(f):
    lines = []
    for fid, field, value in atom_list(f):
        if "\n" in value or "\n" in fid:          # one atom per line, or parse_b cannot invert it
            raise ValueError(f"newline in B atom {fid}/{field}")
        if field == "text":
            lines.append(f"[{fid}] {value}")
        else:
            lines.append(f"  {B_LABELS[field]}: {value}")
    return lines


def _b_envelope(task, items, omitted):
    body = [f"Question: {task['question']}", f"Principal: {task['principal']} (policy {task['policy_version']})"]
    for f in items:
        body.extend(_b_lines(f))
    body.append("Omitted for budget (authorized, available on request): " + (", ".join(omitted) or "none"))
    return {"arm": "B", "budget_bytes": task["budget_bytes"], "expand_budget_bytes": task["expand_budget_bytes"],
            "evidence": "\n".join(body), "instructions": SHARED_INSTRUCTION + " " + B_GLOSSARY,
            "output_schema": OUTPUT_SCHEMA}


def parse_b(evidence):
    """Inverse of _b_envelope's body: (question, principal_line, atoms, omitted ids).
    Raises ValueError on any line it cannot attribute to a fact (extra assertions fail)."""
    lines = evidence.split("\n")
    if not lines[0].startswith("Question: ") or not lines[1].startswith("Principal: "):
        raise ValueError("B header malformed")
    question, principal = lines[0][len("Question: "):], lines[1]
    if not lines[-1].startswith("Omitted for budget (authorized, available on request): "):
        raise ValueError("B omitted line missing")
    om = lines[-1].split(": ", 1)[1]
    omitted = [] if om == "none" else om.split(", ")
    out, cur = set(), None
    for ln in lines[2:-1]:
        if ln.startswith("[") and "] " in ln:
            cur = ln[1:ln.index("] ")]
            out.add((cur, "text", ln[ln.index("] ") + 2:]))
        elif ln.startswith("  ") and ": " in ln and cur is not None:
            label, value = ln[2:].split(": ", 1)
            if label not in B_FIELDS:
                raise ValueError(f"unknown B label {label!r}")
            out.add((cur, B_FIELDS[label], value))
        else:
            raise ValueError(f"unattributable B line {ln!r}")
    return question, principal, out, omitted


# --------------------------------------------------------------------------- A
def _a_envelope(task, items, store):
    lines = [f"Question: {task['question']}"]
    for f in items:
        if f["kind"] == "generated":
            lines.append(f"Note: {f['text']}")
            continue
        rows = store.get(f.get("expand") or "", [])
        lines.append(f"Query result ({len(rows)} rows):")
        lines.extend("  " + canonical(r) for r in rows)
    return {"arm": "A", "budget_bytes": task["budget_bytes"], "evidence": "\n".join(lines),
            "instructions": SHARED_INSTRUCTION, "output_schema": OUTPUT_SCHEMA}


# --------------------------------------------------------------------------- selection + render
def select(task, facts, store):
    """Longest prefix of items such that the A, B and C envelopes all fit the budget.
    Returns (kept, omitted_ids) or None when even the empty envelopes do not fit."""
    budget = task["budget_bytes"]
    for n in range(len(facts), -1, -1):
        kept, omitted = facts[:n], [f["id"] for f in facts[n:]]
        if all(bytes_v1(e) <= budget for e in (_c_envelope(task, kept, omitted), _b_envelope(task, kept, omitted),
                                                _a_envelope(task, kept, store))):
            return kept, omitted
    return None


def render_all(task, facts, store):
    sel = select(task, facts, store)
    if sel is None:
        fail = dict(TRANSPORT_FAILURE, budget_bytes=task["budget_bytes"])
        return {"A": fail, "B": fail, "C": fail}, [], []
    kept, omitted = sel
    return ({"A": _a_envelope(task, kept, store), "B": _b_envelope(task, kept, omitted),
             "C": _c_envelope(task, kept, omitted)}, kept, omitted)


def offered_handles(kept):
    return sorted(f["expand"] for f in kept if f.get("expand"))


def expand(handle, store, kept, expand_budget_bytes):
    """Same response for every arm: rows for an offered handle within the expansion budget;
    otherwise a generic error (unknown/unoffered handle, or over budget)."""
    if handle not in offered_handles(kept) or handle not in store:
        return {"error": "not_available"}
    resp = {"handle": handle, "rows": store[handle]}
    if bytes_v1(resp) > expand_budget_bytes:
        return {"error": "expand_over_budget", "handle": handle}
    return resp


# --------------------------------------------------------------------------- equivalence
def check_equivalence(task, envelopes, kept, omitted, store):
    """Exact B/C information equivalence. Returns a list of problems (empty = equivalent)."""
    if envelopes["B"] == envelopes["C"] == envelopes["A"]:          # transport failure everywhere
        return [] if envelopes["C"].get("error") else ["identical non-failure envelopes"]
    if any("error" in envelopes[a] for a in "ABC"):
        return ["transport failure in some arms only"]
    probs = []
    want = set().union(*[atoms(f) for f in kept]) if kept else set()
    items = envelopes["C"]["items"]
    got_c = set().union(*[atoms(f) for f in items]) if items else set()
    try:
        q_b, principal_b, got_b, omitted_b = parse_b(envelopes["B"]["evidence"])
    except ValueError as e:
        return [f"B unparseable: {e}"]
    for name, got in (("C", got_c), ("B", got_b)):
        for a in sorted(want - got):
            probs.append(f"{name} missing {a}")
        for a in sorted(got - want):
            probs.append(f"{name} extra {a}")
    if [f["id"] for f in items] != [f["id"] for f in kept]:
        probs.append("C item ids/order differ from the kept facts")
    if q_b != task["question"] or envelopes["C"]["question"] != task["question"]:
        probs.append("question differs")
    if principal_b != f"Principal: {task['principal']} (policy {task['policy_version']})":
        probs.append("B principal line differs")
    if omitted_b != omitted or envelopes["C"]["omitted_authorized_items"] != omitted:
        probs.append("omitted ids differ")
    for k in ("budget_bytes", "expand_budget_bytes", "output_schema"):
        if envelopes["B"].get(k) != envelopes["C"].get(k):
            probs.append(f"{k} differs")
    ib, ic = envelopes["B"]["instructions"], envelopes["C"]["instructions"]
    if not (ib.startswith(SHARED_INSTRUCTION + " ") and ic.startswith(SHARED_INSTRUCTION + " ")):
        probs.append("shared instruction differs")
    elif (sha256(ib[len(SHARED_INSTRUCTION) + 1:]), sha256(ic[len(SHARED_INSTRUCTION) + 1:])) != GLOSSARY_PAIR:
        probs.append("glossary pair is not the registered pair")
    for h in offered_handles(kept):                  # expansion matched for every offered handle
        rb = expand(h, store, kept, envelopes["B"]["expand_budget_bytes"])
        rc = expand(h, store, kept, envelopes["C"]["expand_budget_bytes"])
        if canonical(rb) != canonical(rc):
            probs.append(f"expansion differs for {h}")
    return probs
