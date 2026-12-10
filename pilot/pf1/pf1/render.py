"""Arm renderers (A diagnostic, B strong conventional, C typed package), static pre-read
checks, shared budget selection and the exact B/C information-equivalence check.

Order of operations for one task (render_task):
  1. static checks BEFORE any data access: budget < MIN_ENVELOPE -> out-of-band
     `budget_below_minimum`; principal with no readable partition -> generic deny. Both are
     identical in every arm and every hidden world, and perform zero source reads;
  2. authorized view -> ONE canonical fact set (facts.py);
  3. joint selection: the longest prefix of whole items (a conflict and all its sides is one
     item; never a partial assertion) for which the A, B and C envelopes all fit the budget;
     if not even the empty-item envelope fits -> out-of-band `budget_insufficient`;
  4. B is a deterministic labelled line format inverted by `parse_b`; C is typed JSON.

Equivalence (`check_equivalence`) compares MULTISETS of fact-associated atoms, enforces the
exact C item schema (unknown fields rejected, unique ids/atoms), and checks matched
question, vocabulary, request identity, principal, omitted ids, expandable handles,
budgets, expansion caps, schema and the registered glossary pair."""
import hashlib
import json
from collections import Counter

from .canon import bytes_v1, canonical, sha256
from .facts import ITEM_FIELDS, KINDS, fact_set
from .world import authorized_view, has_access

OUTPUT_SCHEMA = {"status": ["answered", "qualified", "conflict", "abstain"], "answer_value": "token from vocabulary or null",
                 "scope_level": ["viewer", "source", "world", "unknown"], "cited_ids": "list of item ids"}
SHARED_INSTRUCTION = (
    "Answer only from the provided evidence. Reply with exactly one JSON object with keys status, answer_value, "
    "scope_level, cited_ids. answer_value must be a token from the vocabulary or null. scope_level: viewer = within "
    "what this principal can read; source = per the named source(s), no world claim; world = a claim about the whole "
    "world; unknown = no claim. Use status conflict with value 'conflict' for unresolved disagreement; abstain with "
    "null value and unknown scope when the evidence does not support an answer. Citation rule: cite only ids that "
    "label an evidence item or a disagreeing record; when you report a conflict, cite the id of every disagreeing "
    "record; witness ids listed inside an item are details of that item and are not citable. You may request an "
    "expansion with {\"expand\": \"<handle>\"} for an advertised handle.")
C_GLOSSARY = (
    "Labels: 'valid@S:v' = checked against snapshot v of source S, the latest verified; 'historical@S:v' = an older "
    "snapshot, current state not verified; scope 'viewer' = only partitions this principal can read; scope 'global' "
    "= the whole named source(s), not the world; 'absent_in_source' = absent within the item's scope; "
    "'absent_in_world' = certified world coverage; 'rule' = registered derivation rule version; 'read' = completeness of the read of your authorized slice; 'generated' items are unverified assertions; 'conflict' lists "
    "every visible disagreeing record by its own id, no precedence; 'omitted_authorized_items' are authorized items "
    "left out for budget, not shown and not expandable; only 'expandable_handles' can be expanded. Cite item ids.")
B_GLOSSARY = (
    "Notes: 'valid@S:v' means checked against snapshot v of source S, the latest verified; 'historical@S:v' means "
    "an older snapshot, current state not verified; viewer scope means only partitions you can read; global scope "
    "means the whole named source(s), not the world; 'absent_in_source' means absent within the stated scope; "
    "'absent_in_world' means certified world coverage; the derivation rule is the registered rule version; read completeness refers to the read of your authorized slice; generated notes are unverified assertions; disagreeing "
    "records are each listed with their own id and no precedence applies; items omitted for budget are authorized "
    "but not shown and not expandable; only the listed expandable handles can be expanded. Cite the bracketed ids.")
GLOSSARY_PAIR = (sha256(B_GLOSSARY), sha256(C_GLOSSARY))
EXPAND_CAPS = {"max_calls": 2, "max_bytes": 4000}

B_LABELS = {"kind": "Evidence status", "entailment": "Support", "freshness": "Freshness", "absence": "Absence level",
            "value": "Value", "precedence": "Precedence", "rule": "Derivation rule", "read": "Read completeness", "scope.kind": "Scope",
            "scope.principal": "Visible to principal", "scope.policy_version": "Under policy",
            "scope.source": "Source snapshot", "witness": "Witness record", "side": "Disagreeing record",
            "not_covered": "Not covered", "expand": "Expand handle"}
B_FIELDS = {v: k for k, v in B_LABELS.items()}
assert len(B_FIELDS) == len(B_LABELS)
OMIT_PREFIX = "Omitted for budget (authorized; not shown and not expandable): "
EXPAND_PREFIX = "Expandable handles: "
SCOPE_FIELDS = {"kind", "principal", "policy_version", "sources"}
SIDE_FIELDS = {"id", "source", "snapshot", "value", "freshness"}
HEADER_KEYS = {"principal", "policy_version", "request_id", "request_time", "budget_bytes", "expand_caps", "output_schema"}
ENVELOPE_KEYS = {"C": HEADER_KEYS | {"question", "vocabulary", "items", "omitted_authorized_items",
                                    "expandable_handles", "instructions"},
                 "B": HEADER_KEYS | {"evidence", "instructions"},
                 "A": HEADER_KEYS | {"evidence", "instructions"}}


class OutOfBand(Exception):
    """A request that never produces a package (identical in all arms and hidden worlds)."""


def opaque_request_id(nonce, task_id):
    """Opaque per-task request id: unrecoverable without the run nonce, which stays outside every
    model payload (it is held only in the frozen manifest)."""
    if not isinstance(nonce, str) or len(nonce) < 16:
        raise ValueError("nonce must be a string of at least 16 characters")
    return sha256(nonce + "|" + task_id)[:16]


def task_leaks(task, envelopes):
    """Task-derived identifiers that must never reach a model payload; returns found leaks."""
    tid = task.get("task_id", "")
    banned = [x for x in (tid, sha256(tid)[:16], hashlib.sha256(tid.encode()).hexdigest()[:16],
                          tid.encode().hex()[:16]) if x]
    leaks = []
    for arm, env in envelopes.items():
        text = canonical(env)
        leaks += [f"{arm}: {b!r}" for b in banned if b in text]
    if task.get("request_id") in banned:
        leaks.append("request_id is task-derived")
    return sorted(set(leaks))


def min_envelope(principal):
    """S0 §0 / addendum: canonical UTF-8 length of the generic unknown envelope."""
    return bytes_v1({"items": [{"kind": "unknown"}], "principal": principal, "request_id": "0" * 16,
                     "request_time": "2026-01-01T00:00:00Z"})


def oob(reason, task):
    return {"error": reason, "principal": task["principal"], "request_id": task["request_id"],
            "request_time": task["request_time"]}


# --------------------------------------------------------------------------- atoms
def _side(sd):
    return f"{sd['id']} {sd['source']}@{sd['snapshot']}={canonical(sd['value'])} [{sd['freshness']}]"


def _str_list(x):
    return isinstance(x, list) and all(isinstance(v, str) for v in x)


def _scalar(x):
    return x is None or isinstance(x, (str, bool, int, float))


def item_problems(item):
    """Exact recursive C item schema; returns a list of problems."""
    if not isinstance(item, dict):
        return ["item is not an object"]
    i, p = item.get("id"), []
    if set(item) - ITEM_FIELDS:
        p.append(f"{i}: unknown fields {sorted(set(item) - ITEM_FIELDS)}")
    if not isinstance(i, str) or item.get("kind") not in KINDS or not isinstance(item.get("text"), str):
        p.append(f"{i}: id/kind/text missing or malformed")
    for k in ("entailment", "freshness", "absence", "precedence", "rule", "read"):
        if k in item and not isinstance(item[k], str):
            p.append(f"{i}: {k} must be a string")
    if "value" in item and not _scalar(item["value"]):
        p.append(f"{i}: value must be a JSON scalar")
    for k in ("witnesses", "not_covered"):
        if k in item and not _str_list(item[k]):
            p.append(f"{i}: {k} must be a list of strings")
    if "expand" in item and not (item["expand"] is None or isinstance(item["expand"], str)):
        p.append(f"{i}: expand must be a string or null")
    sc = item.get("scope")
    if not isinstance(sc, dict) or set(sc) - SCOPE_FIELDS or not isinstance(sc.get("kind"), str):
        p.append(f"{i}: malformed scope")
    else:
        for k in ("principal", "policy_version"):
            if k in sc and not isinstance(sc[k], str):
                p.append(f"{i}: scope.{k} must be a string")
        srcs = sc.get("sources", [])
        if not isinstance(srcs, list) or any(not isinstance(x, dict) or set(x) != {"source", "snapshot"}
                                             or not all(isinstance(v, str) for v in x.values()) for x in srcs):
            p.append(f"{i}: malformed scope.sources")
    sides = item.get("sides", [])
    if not isinstance(sides, list):
        p.append(f"{i}: sides must be a list")
    else:
        for sd in sides:
            if not isinstance(sd, dict) or set(sd) != SIDE_FIELDS or not _scalar(sd.get("value")) or \
                    not all(isinstance(sd.get(k), str) for k in ("id", "source", "snapshot", "freshness")):
                p.append(f"{i}: malformed side")
    return p


def atom_list(fact):
    """Ordered LOSSLESS atoms (id, field, canonical-JSON value) of one fact; assumes a valid
    item. Every value is canonical JSON, so "true" (string) and true (boolean) differ."""
    fid, out = fact["id"], []

    def add(k, v):
        out.append((fid, k, canonical(v)))
    add("text", fact["text"])
    for k in ("kind", "entailment", "freshness", "absence"):
        if fact.get(k) is not None:
            add(k, fact[k])
    if "value" in fact:
        add("value", fact["value"])
    for k in ("precedence", "rule", "read"):
        if k in fact:
            add(k, fact[k])
    sc = fact.get("scope", {})
    add("scope.kind", sc.get("kind"))
    for k in ("principal", "policy_version"):
        if k in sc:
            add("scope." + k, sc[k])
    for x in sc.get("sources", []):
        add("scope.source", x)
    for w in fact.get("witnesses", []):
        add("witness", w)
    for sd in fact.get("sides", []):
        add("side", sd)
    for n in fact.get("not_covered", []):
        add("not_covered", n)
    if fact.get("expand"):
        add("expand", fact["expand"])
    return out


def cited_ids(facts):
    out = []
    for f in facts:
        out.append(f["id"])
        out.extend(sd["id"] for sd in f.get("sides", []))
    return out


def expandable_handles(kept):
    return sorted(f["expand"] for f in kept if f.get("expand"))


# --------------------------------------------------------------------------- envelopes
def _header(task):
    return {"principal": task["principal"], "policy_version": task["policy_version"], "request_id": task["request_id"],
            "request_time": task["request_time"], "budget_bytes": task["budget_bytes"], "expand_caps": EXPAND_CAPS,
            "output_schema": OUTPUT_SCHEMA}


def _vocab_line(task):
    return "Vocabulary: " + ", ".join(task["vocabulary"])


def _c_envelope(task, items, omitted):
    return dict(_header(task), question=task["question"], vocabulary=list(task["vocabulary"]), items=items,
                omitted_authorized_items=omitted, expandable_handles=expandable_handles(items),
                instructions=SHARED_INSTRUCTION + " " + C_GLOSSARY)


def _b_lines(f):
    """Text line shows the raw text; every labelled line shows the canonical JSON value."""
    lines = []
    for fid, field, value in atom_list(f):
        if "\n" in value or "\n" in fid:
            raise ValueError(f"newline in B atom {fid}/{field}")
        lines.append(f"[{fid}] {f['text']}" if field == "text" else f"  {B_LABELS[field]}: {value}")
    return lines


def _b_envelope(task, items, omitted):
    body = [f"Question: {task['question']}", _vocab_line(task),
            f"Principal: {task['principal']} (policy {task['policy_version']})"]
    for f in items:
        body.extend(_b_lines(f))
    body.append(OMIT_PREFIX + (", ".join(omitted) or "none"))
    body.append(EXPAND_PREFIX + (", ".join(expandable_handles(items)) or "none"))
    return dict(_header(task), evidence="\n".join(body), instructions=SHARED_INSTRUCTION + " " + B_GLOSSARY)


def a_citable_ids(items, store):
    """A's honest row-level citation namespace: the ids of the rows and notes A shows."""
    ids = []
    for f in items:
        if f["kind"] == "generated":
            ids.append(f["id"])
        else:
            ids.extend(r["id"] for r in store.get(f.get("expand") or "", []))
    return ids


def _a_envelope(task, items, store):
    lines = [f"Question: {task['question']}", _vocab_line(task)]
    for f in items:
        if f["kind"] == "generated":
            lines.append(f"Note [{f['id']}]: {f['text']}")
            continue
        rows = store.get(f.get("expand") or "", [])
        lines.append(f"Query result ({len(rows)} rows):")
        lines.extend("  " + canonical(r) for r in rows)
    lines.append(EXPAND_PREFIX + (", ".join(expandable_handles(items)) or "none"))
    return dict(_header(task), evidence="\n".join(lines), instructions=SHARED_INSTRUCTION)


def parse_b(evidence):
    """(question, vocab_line, principal_line, atoms LIST, omitted, handles). Raises on any
    unattributable line, unknown label or malformed header/footer."""
    lines = evidence.split("\n")
    if len(lines) < 5 or not lines[0].startswith("Question: ") or not lines[1].startswith("Vocabulary: ") \
            or not lines[2].startswith("Principal: "):
        raise ValueError("B header malformed")
    if not lines[-2].startswith(OMIT_PREFIX) or not lines[-1].startswith(EXPAND_PREFIX):
        raise ValueError("B footer malformed")
    split = lambda s, pre: [] if s[len(pre):] == "none" else s[len(pre):].split(", ")
    out, cur = [], None
    for ln in lines[3:-2]:
        if ln.startswith("[") and "] " in ln:
            cur = ln[1:ln.index("] ")]
            out.append((cur, "text", canonical(ln[ln.index("] ") + 2:])))
        elif ln.startswith("  ") and ": " in ln and cur is not None:
            label, value = ln[2:].split(": ", 1)
            if label not in B_FIELDS:
                raise ValueError(f"unknown B label {label!r}")
            try:
                if canonical(json.loads(value)) != value:
                    raise ValueError
            except ValueError:
                raise ValueError(f"B value is not canonical JSON: {value!r}")
            out.append((cur, B_FIELDS[label], value))
        else:
            raise ValueError(f"unattributable B line {ln!r}")
    return (lines[0][len("Question: "):], lines[1], lines[2], out, split(lines[-2], OMIT_PREFIX),
            split(lines[-1], EXPAND_PREFIX))


# --------------------------------------------------------------------------- render
def select(task, facts, store):
    budget = task["budget_bytes"]
    for n in range(len(facts), -1, -1):
        kept, omitted = facts[:n], [f["id"] for f in facts[n:]]
        if all(bytes_v1(e) <= budget for e in (_c_envelope(task, kept, omitted), _b_envelope(task, kept, omitted),
                                                _a_envelope(task, kept, store))):
            return kept, omitted
    return None


def render_task(task, world, policy):
    """-> (envelopes{A,B,C}, kept, omitted, store). Out-of-band outcomes return the same
    error envelope for every arm with kept=omitted=[] and an empty store."""
    if task["budget_bytes"] < min_envelope(task["principal"]):
        e = oob("budget_below_minimum", task)
        return {"A": e, "B": e, "C": e}, [], [], {}
    if not has_access(policy, task["principal"]):
        e = oob("access_denied", task)                       # generic deny: no reason, no counts
        return {"A": e, "B": e, "C": e}, [], [], {}
    view = authorized_view(world, policy, task["principal"])
    facts, store = fact_set(view, task["requests"], task.get("source_contract"))
    sel = select(task, facts, store)
    if sel is None:
        e = oob("budget_insufficient", task)
        return {"A": e, "B": e, "C": e}, [], [], {}
    kept, omitted = sel
    store = {h: store[h] for h in expandable_handles(kept)}  # only advertised handles are expandable
    envs = {"A": _a_envelope(task, kept, store), "B": _b_envelope(task, kept, omitted),
            "C": _c_envelope(task, kept, omitted)}
    leaks = task_leaks(task, envs)
    if leaks:
        raise ValueError(f"task-derived identifiers in the model payload: {leaks}")
    return envs, kept, omitted, store


# --------------------------------------------------------------------------- equivalence
def check_equivalence(task, envelopes, kept, omitted, store):
    """Exact B/C information equivalence; returns a list of problems (empty = equivalent)."""
    errs = [a for a in "ABC" if "error" in envelopes[a]]
    if errs:
        return [] if len(errs) == 3 and envelopes["A"] == envelopes["B"] == envelopes["C"] else \
            ["out-of-band outcome differs between arms"]
    probs = []
    for a in "ABC":
        if set(envelopes[a]) != ENVELOPE_KEYS[a]:
            probs.append(f"{a} envelope fields differ from the schema: {sorted(set(envelopes[a]) ^ ENVELOPE_KEYS[a])}")
        if bytes_v1(envelopes[a]) > task["budget_bytes"]:
            probs.append(f"{a} envelope exceeds the budget")
    for f in kept:
        probs.extend(item_problems(f))
    items = envelopes["C"].get("items")
    if not isinstance(items, list):
        return ["C items missing"]
    for it in items:
        probs.extend(item_problems(it))
    if probs:
        return probs
    want = Counter(a for f in kept for a in atom_list(f))
    got_c = Counter(a for f in items for a in atom_list(f))
    try:
        q_b, vocab_b, principal_b, atoms_b, omitted_b, handles_b = parse_b(envelopes["B"]["evidence"])
    except ValueError as e:
        return [f"B unparseable: {e}"]
    got_b = Counter(atoms_b)
    for name, got in (("C", got_c), ("B", got_b)):
        for a in sorted((want - got).elements()):
            probs.append(f"{name} missing {a}")
        for a in sorted((got - want).elements()):
            probs.append(f"{name} extra {a}")
    ids = cited_ids(items)
    if len(ids) != len(set(ids)):
        probs.append("duplicate item/side ids")
    if [f["id"] for f in items] != [f["id"] for f in kept]:
        probs.append("C item ids/order differ from the kept facts")
    if q_b != task["question"] or envelopes["C"].get("question") != task["question"]:
        probs.append("question differs")
    if vocab_b != _vocab_line(task) or envelopes["C"].get("vocabulary") != list(task["vocabulary"]):
        probs.append("vocabulary differs")
    if principal_b != f"Principal: {task['principal']} (policy {task['policy_version']})":
        probs.append("B principal line differs")
    if omitted_b != omitted or envelopes["C"].get("omitted_authorized_items") != omitted:
        probs.append("omitted ids differ")
    want_h = expandable_handles(kept)
    if len(want_h) != len(set(want_h)):
        probs.append("duplicate expand handles")
    for f in kept:                                  # expansion content = exactly the fact's rows
        if f.get("expand"):
            ids = sorted(r.get("id") for r in store.get(f["expand"], []))
            want = sorted(f.get("witnesses", [])) or sorted(sd["id"] for sd in f.get("sides", []))
            if ids != want:
                probs.append(f"expansion content of {f['expand']} differs from the fact's records")
    if handles_b != want_h or envelopes["C"].get("expandable_handles") != want_h or sorted(store) != want_h:
        probs.append("expandable handles differ")
    for k in _header(task):
        if not (envelopes["A"].get(k) == envelopes["B"].get(k) == envelopes["C"].get(k) == _header(task)[k]):
            probs.append(f"{k} differs")
    ib, ic = envelopes["B"].get("instructions", ""), envelopes["C"].get("instructions", "")
    if not (ib.startswith(SHARED_INSTRUCTION + " ") and ic.startswith(SHARED_INSTRUCTION + " ")):
        probs.append("shared instruction differs")
    elif (sha256(ib[len(SHARED_INSTRUCTION) + 1:]), sha256(ic[len(SHARED_INSTRUCTION) + 1:])) != GLOSSARY_PAIR:
        probs.append("glossary pair is not the registered pair")
    if envelopes["A"].get("instructions") != SHARED_INSTRUCTION:
        probs.append("A instruction differs")
    return probs
