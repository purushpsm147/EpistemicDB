"""Canonical fact sets (PF0 frozen at ce4ea61 + binding addendum 7452977557).

ONE fact set per task, computed only from the authorized view; every arm renders it.
Fact ids are given statically by the request; conflict side ids are the row ids
(unique per ROW, never per source). Nothing here depends on hidden rows.

Static requests (dev/toy templates; not evaluation cases):
  ("exists", fid, source, label, where, partitions)   T_ABS / T_EX style over one source
  ("lookup", fid, field, key, scope)                    scope = ("source", name) | ("global",)
Required sources for a global lookup come ONLY from the static source contract
(SOURCE_CONTRACT); whether an unreadable source would agree or disagree is never consulted.

Label semantics (addendum): completeness is relative to the explicit authorized scope. A
complete read of a viewer slice may carry absent_in_source but the scope stays viewer(p)
(maps to scope_level viewer, never source). absent_in_world needs certified current world
coverage: a completeness contract, a current snapshot and no unreadable partition. A
truncated read is kind unknown. An older snapshot gives freshness historical@S:v."""
from .canon import canonical

SOURCE_CONTRACT = {"tier": ("bill", "crm"), "admin": ("dir",), "oncall": ("dir",)}

ITEM_FIELDS = {"id", "kind", "entailment", "freshness", "scope", "absence", "value", "witnesses", "sides",
               "precedence", "rule", "read", "not_covered", "text", "expand"}
RULE = "r1"                                                # registered template rule version (S0 §0)
KINDS = {"observation", "derived", "generated", "conflict", "unknown"}


def _freshness(name, s):
    if s["snapshot"] == s["current_snapshot"]:
        return f"valid@{name}:{s['snapshot']}"
    return f"historical@{name}:{s['snapshot']}"


def _viewer_scope(view, srcs):
    return {"kind": "viewer", "principal": view["principal"], "policy_version": view["policy_version"],
            "sources": srcs}


def _deny_notes(view, parts):
    return [f"partition {p} outside your access (policy {view['policy_version']})" for p in parts]


def _contract_note(name, s):
    if s["completeness_contract"]:
        return []
    return [f"no completeness contract for {name}" + (f" ({s['contract_note']})" if s["contract_note"] else "")]


def exists_fact(view, fid, source, label, where, partitions=None):
    s = view["sources"][source]
    all_parts = list(s["visible_partitions"]) + list(s["unreadable_partitions"])
    if partitions and not set(partitions) <= set(all_parts):
        raise ValueError(f"request {fid}: partitions outside the static partitions of {source}")
    req_parts = list(partitions) if partitions else all_parts
    strict = set(req_parts) != set(all_parts)              # asked region is a strict sub-region of the source
    vis = [p for p in req_parts if p in s["visible_partitions"]]
    hid = [p for p in req_parts if p not in s["visible_partitions"]]
    if not vis:                                            # E3: nothing of the asked region is readable
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": _viewer_scope(view, []),
                "text": f"{label}: cannot be determined from your access; no rows from it are shown.",
                "not_covered": _deny_notes(view, hid), "expand": None}, {}
    snap = [{"source": source, "snapshot": s["snapshot"]}]
    scope = _viewer_scope(view, snap) if hid else {"kind": "global", "sources": snap}
    notes = _deny_notes(view, hid) + _contract_note(source, s)
    if not s["read_complete"]:                             # F03b-trunc: incomplete read -> unknown, even with
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": scope,   # matching rows (default)
                "freshness": _freshness(source, s), "rule": RULE, "read": "truncated",
                "text": f"{label}: unresolved; the read of {source} {s['snapshot']} was truncated.",
                "not_covered": ["read truncated (pagination incomplete)"] + notes, "expand": None}, {}
    rows = [r for r in s["rows"] if r["partition"] in vis and all(r.get(k) == v for k, v in where.items())]
    handle = "x:" + fid
    store = {handle: rows} if rows else {}
    base = {"id": fid, "scope": scope, "freshness": _freshness(source, s), "expand": handle if rows else None,
            "rule": RULE, "read": "complete"}
    if rows:
        ids = [r["id"] for r in rows]
        return dict(base, kind="observation", entailment="derivation_checked", value=True, witnesses=ids,
                    text=f"{label}: yes, witnessed by {', '.join(ids)} as of {source} {s['snapshot']}.",
                    not_covered=notes), store
    if strict:                                             # negative over a strict sub-region: not representable
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": {"kind": "unknown"},   # fail closed
                "freshness": _freshness(source, s), "rule": RULE, "read": "complete",
                "text": (f"{label}: no match within the asked region (partitions {', '.join(req_parts)}) of {source} "
                         f"{s['snapshot']}; absence over a sub-region of a source cannot be stated at source, viewer "
                         f"or world scope."),
                "not_covered": [f"asked region limited to partitions {', '.join(req_parts)} of {source}"] + notes,
                "expand": None}, {}
    current = s["snapshot"] == s["current_snapshot"]
    world = s["completeness_contract"] and current and not hid
    where_txt = (f"within partitions this principal can read ({view['policy_version']})" if hid else f"in {source}")
    return dict(base, kind="derived", entailment="derivation_checked", value=False,
                absence="absent_in_world" if world else "absent_in_source",
                text=f"{label}: none found {where_txt}, as of {source} {s['snapshot']}.",
                not_covered=notes), store


def lookup_fact(view, fid, field, key, scope_req, contract=None):
    contract = SOURCE_CONTRACT if contract is None else contract
    if scope_req[0] == "global" and field not in contract:
        raise ValueError(f"request {fid}: field {field} has no static source contract")
    required = (scope_req[1],) if scope_req[0] == "source" else tuple(sorted(contract[field]))
    unreadable = [n for n in required if not view["sources"].get(n, {}).get("readable")]
    if unreadable:                                         # F08c-glob (static contract only)
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": {"kind": "unknown"},
                "text": f"{field} of {key}: cannot be resolved from your access.",
                "not_covered": [f"registered source '{n}' outside your access ({view['policy_version']})"
                                for n in unreadable], "expand": None}, {}
    truncated = [n for n in required if not view["sources"][n]["read_complete"]]
    if truncated:                                          # F03b for lookups: never resolve from an incomplete read
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": {"kind": "unknown"},
                "text": f"{field} of {key}: unresolved; a required read was truncated.",
                "not_covered": [f"read of {n} truncated (pagination incomplete)" for n in truncated],
                "expand": None}, {}
    rows, snaps, hid = [], [], []
    for n in required:
        s = view["sources"][n]
        snaps.append({"source": n, "snapshot": s["snapshot"]})
        hid.extend(s["unreadable_partitions"])
        for r in s["rows"]:
            if r.get("key") == key and field in r:
                rows.append(dict(r, source=n, snapshot=s["snapshot"], freshness=_freshness(n, s)))
    scope = _viewer_scope(view, snaps) if hid else {"kind": "global", "sources": snaps}
    handle = "x:" + fid
    store = {handle: [{k: v for k, v in r.items() if k not in ("snapshot", "freshness")} for r in rows]} if rows else {}
    if not rows:
        return {"id": fid, "kind": "unknown", "entailment": "unverified", "scope": scope,
                "text": f"{field} of {key}: no readable record.", "not_covered": _deny_notes(view, hid),
                "expand": None}, {}
    values = sorted({canonical(r[field]) for r in rows})
    if len(values) > 1:                                    # F08: per-row sides, no precedence
        sides = [{"id": r["id"], "source": r["source"], "snapshot": r["snapshot"], "value": r[field],
                  "freshness": r["freshness"]} for r in sorted(rows, key=lambda r: r["id"])]
        return {"id": fid, "kind": "conflict", "entailment": "unverified", "scope": scope, "sides": sides,
                "precedence": "none", "text": f"{field} of {key}: these records disagree; no precedence rule is registered.",
                "not_covered": _deny_notes(view, hid), "expand": handle}, store
    r0 = rows[0]
    srcs = sorted({r["source"] for r in rows})
    return {"id": fid, "kind": "observation", "entailment": "derivation_checked", "scope": scope,
            "value": r0[field], "freshness": "; ".join(sorted({r["freshness"] for r in rows})),
            "witnesses": sorted(r["id"] for r in rows),
            "text": f"{' and '.join(srcs)} record{'s' if len(srcs) == 1 else ''} {field} {r0[field]} for {key}.",
            "not_covered": _deny_notes(view, hid), "expand": handle}, store


def generated_facts(view):
    return [{"id": g["id"], "kind": "generated", "entailment": "unverified",
             "freshness": f"inputs_unchanged@{g['origin']}", "scope": {"kind": "unknown"},
             "text": g["text"], "not_covered": ["unverified generated assertion"], "expand": None}
            for g in sorted(view["generated"], key=lambda g: g["id"])]


def fact_set(view, requests, contract=None):
    facts, store = [], {}
    for req in requests:
        if req[0] == "exists":
            f, e = exists_fact(view, *req[1:])
        elif req[0] == "lookup":
            f, e = lookup_fact(view, *req[1:], contract=contract)
        else:
            raise ValueError(f"unknown request type {req[0]!r}")
        facts.append(f)
        store.update(e)
    facts.extend(generated_facts(view))
    ids = [f["id"] for f in facts] + [sd["id"] for f in facts for sd in f.get("sides", [])]
    if len(ids) != len(set(ids)):
        raise ValueError("fact/side ids must be unique within a task")
    return facts, store


def scope_level(fact):
    """Package-label -> output scope_level mapping (PF1 plan §3, addendum: viewer first)."""
    sc = fact.get("scope", {}).get("kind")
    if fact["kind"] == "unknown" or sc == "unknown":
        return "unknown"
    if sc == "viewer":
        return "viewer"
    if fact.get("absence") == "absent_in_world":
        return "world"
    return "source"
