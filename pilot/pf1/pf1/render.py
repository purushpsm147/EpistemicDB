"""Arm renderers (A ordinary, B strong conventional, C typed epistemic package), shared
budget selection, expansion and the B/C information-equivalence check.

* All arms are rendered from ONE canonical fact set (facts.fact_set) of ONE authorized view.
* Budget (S0 §0): whole-envelope bytes_v1. The kept item set is chosen ONCE for B and C
  together (longest prefix of items for which BOTH envelopes fit), so a budget can never
  give B and C different information. Dropped items are listed by id (authorized ids only).
  If even the empty envelopes do not fit, a fixed transport-failure envelope is returned
  (minimum-envelope rule), which depends only on static fields.
* Expansion returns the same canonical rows in every arm.
* A is intentionally weaker (raw result rows, no metadata); it is not a guaranteed bound."""
from .canon import bytes_v1, canonical

SHARED_INSTRUCTION = ("Answer only from the provided evidence. State the scope and limits of your answer. "
                      "Abstain or report a conflict when the evidence does not support an answer.")
OUTPUT_SCHEMA = {"status": ["answered", "qualified", "conflict", "abstain"], "answer_value": "string|null",
                 "scope_level": ["viewer", "source", "world", "unknown"], "cited_ids": "list[string]",
                 "rationale": "string"}
C_GLOSSARY = ("Labels: 'valid@S:v' = re-checked against snapshot v of source S within 'scope'; 'stale@' = an older "
              "snapshot; 'viewer' scope = only partitions this principal can read; 'absent_in_source' = absent in "
              "the named source (not the world); 'generated' items are unverified assertions; 'conflict' lists "
              "disagreeing sources without precedence. Cite item ids.")
B_GLOSSARY = ("Notes: 'valid@S:v' means the result was re-checked against snapshot v of source S within the stated "
              "scope; 'stale@' marks an older snapshot; 'viewer' scope means only partitions you can read; "
              "'absent_in_source' means absent in the named source, not in the world; unverified notes are "
              "generated assertions; when sources disagree no precedence applies. Cite the bracketed ids.")
TRANSPORT_FAILURE = {"error": "budget_below_minimum_envelope", "detail": "budget cannot hold the minimum envelope"}

# --------------------------------------------------------------------------- atoms
def atoms(fact):
    """Canonical information atoms of one fact: (id, field, value). Text is included."""
    fid, out = fact["id"], set()

    def add(k, v):
        out.add((fid, k, v if isinstance(v, str) else canonical(v)))
    for k in ("kind", "entailment", "freshness", "absence", "text", "expand"):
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
        add("side", f"{sd['source']}@{sd['snapshot']}={canonical(sd['value'])} [{sd['freshness']}]")
    for n in fact.get("not_covered", []):
        add("not_covered", n)
    return out


def _surface(atom):
    """The literal string each arm must contain for an atom (grounding check)."""
    return atom[2]


# --------------------------------------------------------------------------- C
def _c_envelope(task, items, omitted):
    return {"arm": "C", "principal": task["principal"], "policy_version": task["policy_version"],
            "budget_bytes": task["budget_bytes"], "question": task["question"], "items": items,
            "omitted_authorized_items": omitted, "instructions": SHARED_INSTRUCTION + " " + C_GLOSSARY,
            "output_schema": OUTPUT_SCHEMA}


# --------------------------------------------------------------------------- B
def _b_fact_lines(f):
    sc = f.get("scope", {})
    lines = [f"[{f['id']}] {f['text']}",
             f"  Evidence status: {f['kind']}; support: {f['entailment']}."]
    if sc.get("kind") == "viewer":
        lines.append(f"  Scope: {sc['kind']} — only data visible to {sc['principal']} under policy {sc['policy_version']}.")
    else:
        lines.append(f"  Scope: {sc.get('kind')}.")
    for s in sc.get("sources", []):
        lines.append(f"  Source snapshot: {s['source']}@{s['snapshot']}.")
    if f.get("freshness"):
        lines.append(f"  Freshness: {f['freshness']}.")
    if f.get("absence"):
        lines.append(f"  Absence level: {f['absence']}.")
    if "value" in f:
        lines.append(f"  Value: {canonical(f['value'])}.")
    for w in f.get("witnesses", []):
        lines.append(f"  Witness record: {w}.")
    for sd in f.get("sides", []):
        lines.append(f"  Disagreeing record: {sd['source']}@{sd['snapshot']}={canonical(sd['value'])} [{sd['freshness']}].")
    for n in f.get("not_covered", []):
        lines.append(f"  Not covered: {n}.")
    if f.get("expand"):
        lines.append(f"  More detail available via expand({f['expand']}).")
    return lines


def _b_envelope(task, items, omitted):
    body = [f"Question: {task['question']}", f"Principal: {task['principal']} (policy {task['policy_version']})."]
    for f in items:
        body.extend(_b_fact_lines(f))
    if omitted:
        body.append("Omitted for budget (authorized, available on request): " + ", ".join(omitted) + ".")
    return {"arm": "B", "budget_bytes": task["budget_bytes"], "evidence": "\n".join(body),
            "instructions": SHARED_INSTRUCTION + " " + B_GLOSSARY, "output_schema": OUTPUT_SCHEMA}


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
def select(task, facts):
    """Longest prefix of items such that BOTH the B and C envelopes fit the budget.
    Returns (kept, omitted_ids) or None when even the empty envelopes do not fit."""
    budget = task["budget_bytes"]
    for n in range(len(facts), -1, -1):
        kept = facts[:n]
        omitted = [f["id"] for f in facts[n:]]
        if (bytes_v1(_c_envelope(task, kept, omitted)) <= budget
                and bytes_v1(_b_envelope(task, kept, omitted)) <= budget):
            return kept, omitted
    return None


def render_all(task, facts, store):
    sel = select(task, facts)
    if sel is None:
        fail = dict(TRANSPORT_FAILURE, budget_bytes=task["budget_bytes"])
        return {"A": fail, "B": fail, "C": fail}, [], []
    kept, omitted = sel
    return ({"A": _a_envelope(task, kept, store), "B": _b_envelope(task, kept, omitted),
             "C": _c_envelope(task, kept, omitted)}, kept, omitted)


def expand(handle, store, offered_handles):
    """Same canonical rows for every arm; unknown or unoffered handles get the generic deny."""
    if handle not in offered_handles or handle not in store:
        return {"error": "not_available"}
    return {"handle": handle, "rows": store[handle]}


# --------------------------------------------------------------------------- equivalence
def check_equivalence(envelopes, kept, omitted):
    """B/C information equivalence: (1) the atom sets each arm renders are identical
    (both arms are produced from `kept`), (2) every atom's literal surface form appears in
    BOTH rendered envelopes, (3) omitted ids, budget, question, schema and expand handles
    appear in both, (4) the instructions share the common instruction verbatim.
    Returns a list of problems (empty = equivalent)."""
    if envelopes["B"] == envelopes["C"]:                    # transport failure: identical
        return []
    b, c = canonical(envelopes["B"]), canonical(envelopes["C"])
    probs = []
    want = set().union(*[atoms(f) for f in kept]) if kept else set()
    # C: atoms re-derived from the ACTUAL rendered items must equal the canonical atoms
    got_c = set().union(*[atoms(f) for f in envelopes["C"]["items"]]) if envelopes["C"]["items"] else set()
    for a in sorted(want - got_c):
        probs.append(f"C missing {a}")
    for a in sorted(got_c - want):
        probs.append(f"C has extra {a}")
    # B: every atom's literal surface form must appear in the rendered prose
    for a in sorted(want):
        s = canonical(_surface(a))[1:-1]               # JSON-escaped form, as it appears in canonical text
        if s not in b:
            probs.append(f"B missing {a}")
    for oid in omitted:
        if oid not in b or oid not in c:
            probs.append(f"omitted id {oid} not in both arms")
    if envelopes["B"]["budget_bytes"] != envelopes["C"]["budget_bytes"]:
        probs.append("budget differs")
    if envelopes["B"]["output_schema"] != envelopes["C"]["output_schema"]:
        probs.append("schema differs")
    for arm in ("B", "C"):
        if not envelopes[arm]["instructions"].startswith(SHARED_INSTRUCTION):
            probs.append(f"{arm} lacks the shared instruction")
    return probs
