"""Canonical fact sets: ONE per task, computed only from the authorized view.

Every arm is rendered from this fact set, so B and C carry the same information by
construction, and the equivalence checker (render.check_equivalence) verifies it.
Fact ids and expand handles depend only on the request and static source names, never on
row contents, so they cannot leak hidden data.

Toy request templates (not evaluation cases, not binding PF0 semantics):
  ("exists", source, label, where)        absence / existence over one source
  ("lookup", field, key, [sources])       value lookup across named sources (conflict)
Generated items in the view become kind "generated", entailment "unverified"."""
from .canon import canonical, sha256


def _fid(prefix, *parts):
    return f"{prefix}:{sha256(list(parts))[:8]}"


def _matches(row, where):
    return all(row.get(k) == v for k, v in where.items())


def _freshness(src_name, src):
    if src["snapshot"] == src["current_snapshot"]:
        return f"valid@{src_name}:{src['snapshot']}"
    return f"stale@{src_name}:{src['snapshot']}(newer:{src['current_snapshot']})"


# F08c: explicit default pending the PF0 errata: a lookup's scope is the requested sources
# the principal can statically read ("source_only"); no global resolution is claimed.
STATIC_SCOPE_MODE = "source_only"


def _scope(view, src_names):
    srcs = [{"source": n, "snapshot": view["sources"][n]["snapshot"]} for n in src_names]
    hidden = any(view["sources"][n]["unreadable_partitions"] for n in src_names)
    if hidden:
        return {"kind": "viewer", "principal": view["principal"], "policy_version": view["policy_version"],
                "sources": srcs}
    return {"kind": "source", "sources": srcs}


def _static_not_covered(view, src_name):
    s = view["sources"][src_name]
    out = [f"partition {p} outside this principal's access (policy {view['policy_version']})"
           for p in s["unreadable_partitions"]]
    if not s["completeness_contract"]:
        out.append(f"no completeness contract for {src_name}" + (f": {s['contract_note']}" if s["contract_note"] else ""))
    return out


def exists_fact(view, source, label, where):
    fid = _fid("c", "exists", source, label, canonical(where))
    handle = "x" + fid[1:]
    if source not in view["sources"]:
        return {"id": fid, "kind": "unknown", "entailment": "none", "scope": {"kind": "unknown"},
                "text": f"No readable source for: {label}.", "not_covered": [f"{source} not readable by this principal"],
                "expand": None}, {}
    s = view["sources"][source]
    hits = sorted(r["id"] for r in s["rows"] if _matches(r, where))
    base = {"id": fid, "scope": _scope(view, [source]), "freshness": _freshness(source, s), "expand": handle}
    expand = {handle: [r for r in s["rows"] if _matches(r, where)]}
    if hits:
        return dict(base, kind="observation", entailment="direct", value=True, witnesses=hits,
                    text=f"{label}: yes, witnessed by {', '.join(hits)} in {source}:{s['snapshot']}.",
                    not_covered=[]), expand
    if not s["read_complete"]:                       # F03b: truncated read never supports absence
        return dict(base, kind="unknown", entailment="none", absence="none",
                    text=f"{label}: unresolved; the read of {source}:{s['snapshot']} was truncated.",
                    not_covered=["read truncated (pagination incomplete)"] + _static_not_covered(view, source)), expand
    stale = s["snapshot"] != s["current_snapshot"]
    world = s["completeness_contract"] and not s["unreadable_partitions"] and not stale
    if stale:                                       # historical evidence never supports current absence
        absence = "absent_in_historical_snapshot"
    else:
        absence = "absent_in_world" if world else "absent_in_source"
    if world:                                       # world absence is reported with global scope
        base["scope"] = {"kind": "global", "sources": base["scope"]["sources"]}
    where_txt = ("within partitions this principal can read (policy " + view["policy_version"] + ")"
                 if s["unreadable_partitions"] else f"in {source}")
    return dict(base, kind="derived", entailment="derivation_checked", value=False, absence=absence,
                text=f"{label}: none found {where_txt}, as of {source}:{s['snapshot']}.",
                not_covered=_static_not_covered(view, source)), expand


def lookup_fact(view, field, key, sources):
    """Static scope rule (F08c): the set of sources consulted is the requested sources the
    principal can statically read; whether an unreadable source would disagree is never
    consulted or signalled."""
    fid = _fid("c", "lookup", field, key, *sources)
    handle = "x" + fid[1:]
    readable = [n for n in sources if n in view["sources"]]
    vals, rows = [], []
    for n in readable:
        s = view["sources"][n]
        for r in s["rows"]:
            if r.get("key") == key and field in r:
                vals.append({"source": n, "snapshot": s["snapshot"], "value": r[field],
                             "freshness": _freshness(n, s)})
                rows.append(dict(r, source=n))
    expand = {handle: rows}
    if not readable or not vals:
        return {"id": fid, "kind": "unknown", "entailment": "none", "scope": {"kind": "unknown"},
                "text": f"{field} of {key}: no readable record.", "not_covered": ["no readable record"],
                "expand": handle}, expand
    distinct = sorted({canonical(v["value"]) for v in vals})
    scope = _scope(view, sorted({v["source"] for v in vals}))
    if len(distinct) > 1:
        sides = [dict(v, id=f"{fid}#{v['source']}") for v in sorted(vals, key=lambda v: v["source"])]
        return {"id": fid, "kind": "conflict", "entailment": "direct", "scope": scope, "sides": sides,
                "text": f"{field} of {key}: sources disagree; no precedence rule is defined.",
                "not_covered": ["no precedence rule between sources"], "expand": handle}, expand
    v = vals[0]
    kind = "observation"
    return {"id": fid, "kind": kind, "entailment": "direct", "scope": scope, "value": v["value"],
            "freshness": "; ".join(sorted({x["freshness"] for x in vals})),
            "text": f"{field} of {key}: {', '.join(sorted({x['source'] for x in vals}))} record {v['value']}.",
            "not_covered": [], "expand": handle}, expand


def generated_facts(view):
    out = []
    for g in sorted(view["generated"], key=lambda g: g["id"]):
        out.append({"id": g["id"], "kind": "generated", "entailment": "unverified",
                    "freshness": f"inputs_unchanged@{g['origin']}", "scope": {"kind": "unknown"},
                    "text": g["text"], "not_covered": ["unverified generated assertion"], "expand": None})
    return out


def fact_set(view, requests):
    """(facts, expand_store) for a task: requests in order, then generated items."""
    facts, store = [], {}
    for req in requests:
        if req[0] == "exists":
            f, e = exists_fact(view, *req[1:])
        elif req[0] == "lookup":
            f, e = lookup_fact(view, *req[1:])
        else:
            raise ValueError(req[0])
        facts.append(f)
        store.update(e)
    facts.extend(generated_facts(view))
    return facts, store
