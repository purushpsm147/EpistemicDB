"""Policy-side template semantics (protocol §4.1 + addendum 2).

Every function here reads ONLY through a `Reader` (engine.py), which charges
access costs, records fence dependencies and enforces snapshot/API timing.
The two oracle evaluators re-implement truth independently (oracle_a.py,
oracle_b.py) and never import this module.
"""
from dataclasses import dataclass, field
import math

INF = math.inf
TEMPLATE_IDS = ("T1_EXIST_POINT", "T2_EXIST_ANY", "T3_EXIST_CERTIFIED", "T4_MIN_INDEXED", "T5_MIN_SCAN",
                "T6_ABSENT_OVERDUE", "T7_TOP3", "T8_PATH4", "T9_MIN_CERTIFIED")
API_TEMPLATES = ("T3_EXIST_CERTIFIED", "T9_MIN_CERTIFIED")
CAT_TEMPLATES = ("T2_EXIST_ANY", "T3_EXIST_CERTIFIED", "T4_MIN_INDEXED", "T5_MIN_SCAN", "T7_TOP3",
                 "T9_MIN_CERTIFIED")


@dataclass
class Derivation:
    value: object                    # scored value (witnesses are NOT part of it)
    witness: object = None           # internal metadata only (never served)
    O: list = field(default_factory=list)  # [(op, args, result_repr)] every executed read
    expiry: float = INF
    expiry_strict_fresh: bool = True  # T6 true allows fresh serve at equality (False here)
    partitions: frozenset = frozenset()
    evidence_rows: int = 0
    abstain: bool = False            # T3-false under primary API regime
    counters: dict = field(default_factory=dict)  # receipt counter values (for C1/B5)
    o_partitions: frozenset = frozenset()  # partitions of the rows actually observed in O
    rk_version: object = None        # version of the R(K) membership index at the snapshot


def _elig_order(rows):
    """rows: [(sid, rec)] -> eligible sorted by (price, id)."""
    return sorted(((r["price"], sid) for sid, r in rows if r["eligible"]))


def derive(item, rd, ctx_fact=None):
    """Fresh derivation of `item` through reader `rd` over the FULL declared domain."""
    tid, p = item.template, item.params
    d = Derivation(value=None)
    if tid == "T1_EXIST_POINT":
        r = rd.point_sup(p["w"], O=d.O)
        d.value = bool(r is not None and r["eligible"] and r["category"] == p["k"])
        d.partitions = frozenset([rd.part_of_sup(p["w"], r)])
        d.evidence_rows = 1
    elif tid in ("T2_EXIST_ANY", "T4_MIN_INDEXED", "T7_TOP3", "T9_MIN_CERTIFIED"):
        lim = {"T2_EXIST_ANY": 1, "T4_MIN_INDEXED": 1, "T7_TOP3": 4, "T9_MIN_CERTIFIED": 1}[tid]
        rows = rd.probe_cat(p["k"], lim, O=d.O)
        d.evidence_rows = len(rows)
        if tid == "T2_EXIST_ANY":
            d.value = bool(rows)
            d.witness = rows[0][1] if rows else None
        elif tid == "T4_MIN_INDEXED":
            d.value = (rows[0][1], rows[0][0]) if rows else None
        elif tid == "T7_TOP3":
            d.value = tuple(sid for _, sid in rows[:3])
        else:  # T9
            if not rows:
                d.value = None
            else:
                price, w = rows[0]
                valid, exp = rd.api(w, O=d.O)
                d.value = (w, price, bool(valid))
                d.expiry = exp if valid else INF   # addendum 2
                d.evidence_rows += 1
        d.partitions = rd.cat_partitions(p["k"]) | (frozenset([rd.API]) if tid == "T9_MIN_CERTIFIED" else frozenset())
        d.counters["cat"] = rd.cat_counter_value(p["k"])
    elif tid == "T3_EXIST_CERTIFIED":
        rows = rd.scan_cat(p["k"], O=d.O)
        d.evidence_rows = len(rows)
        found = None
        for price, sid in _elig_order(rows):
            valid, exp = rd.api(sid, O=d.O)
            d.evidence_rows += 1
            if valid:
                found = (sid, exp)
                break
        if found:
            d.value, d.witness, d.expiry = True, found[0], found[1]   # strict (addendum 2)
        else:
            d.value, d.abstain = False, True   # multi-call unversioned negative: abstain (§4.3a)
        d.partitions = rd.cat_partitions(p["k"]) | frozenset([rd.API])
        d.counters["cat"] = rd.cat_counter_value(p["k"])
    elif tid == "T5_MIN_SCAN":
        rows = rd.scan_cat(p["k"], O=d.O)
        el = _elig_order(rows)
        d.value = (el[0][1], el[0][0]) if el else None
        d.evidence_rows = len(rows)
        d.partitions = rd.cat_partitions(p["k"])
        d.counters["cat"] = rd.cat_counter_value(p["k"])
    elif tid == "T6_ABSENT_OVERDUE":
        rows = rd.scan_inv(p["u"], O=d.O)
        t = rd.clock          # time-dependent truth evaluated at the read clock (= t_serve)
        unpaid = [r["due_tick"] for _, r in rows if not r["paid"]]
        overdue = [x for x in unpaid if x < t]
        d.value = not overdue
        d.expiry = (min(unpaid) if unpaid else INF) if d.value else INF
        d.expiry_strict_fresh = False   # fresh T6 true may serve at equality
        d.evidence_rows = len(rows)
        d.partitions = frozenset([rd.part_of_cust(p["u"])])
        d.counters["inv"] = rd.inv_counter_value(p["u"])
    elif tid == "T8_PATH4":
        reach, parent, comms = rd.bfs4(p["x"], O=d.O)
        y = p["y"]
        d.value = y in reach
        if d.value:
            path, n = [], y
            while n != p["x"]:
                path.append((parent[n], n))
                n = parent[n]
            d.witness = tuple(reversed(path))
        d.partitions = frozenset(comms)
        d.evidence_rows = len(reach)
        d.counters["graph"] = rd.graph_version_value()
    else:
        raise ValueError(tid)

    # R(K) = partitions(O) | partitions(D(c)) (§5.3); the observed partitions are kept
    # separately so a stored receipt keeps them until it is replaced.
    d.o_partitions = observed_partitions(d.O, rd)
    d.partitions = frozenset(d.partitions) | d.o_partitions
    d.rk_version = d.counters.get("cat") if tid in CAT_TEMPLATES else d.counters.get("graph")

    # latent injections (P11): unlogged extra row (L1) is read by f but NOT recorded in O,
    # so its partition is not in the policy-declared R(K) (the oracle includes it)
    if "L1_extra_row" in item.latent:
        extra = rd.point_sup(item.latent["L1_extra_row"], O=None, unlogged=True)
        d.value = bool(d.value) and bool(extra is not None and extra["eligible"])
    if item.latent.get("L2"):
        d.value = (bool(ctx_fact), d.value)
    return d


def observed_partitions(O, rd):
    """Partitions of every row/result the derivation observed (gateway partition labels)."""
    parts = set()
    for op, args, res in O:
        if op == "point_sup":
            parts.add(rd.part_of_sup(args, res))
        elif op == "probe_cat":
            parts |= {rd.part_of_sup(sid) for _, sid in res}
        elif op == "scan_cat":
            parts |= {rd.part_of_sup(sid, r) for sid, r in res}
        elif op == "scan_inv":
            parts |= {rd.part_of_cust(r["customer"]) for _, r in res}
        elif op == "api":
            parts.add(rd.API)
        elif op == "adj":
            parts.add(rd.part_of_node(args))
            parts |= {rd.part_of_node(n) for n in res}
    return frozenset(parts)


def validate_c1(item, entry, rd):
    """Template materiality validator (proof-conditional under A1-A4). Returns True iff
    the stored value is still sufficient at this snapshot. Uses the DECLARED domain
    (L3 omission applies here, not to fresh derivation)."""
    tid, p, v = item.template, item.params, entry.value
    regs = rd.declared_regions(item)
    if tid == "T1_EXIST_POINT":
        r = rd.point_sup(p["w"])
        return bool(r is not None and r["eligible"] and r["category"] == p["k"]) == v
    if tid == "T2_EXIST_ANY":
        if v:
            r = rd.point_sup(entry.witness) if entry.witness is not None else None
            if r is not None and r["eligible"] and r["category"] == p["k"]:
                return True
            return bool(rd.probe_cat(p["k"], 1, regions=regs))
        return not rd.probe_cat(p["k"], 1, regions=regs)
    if tid == "T3_EXIST_CERTIFIED":
        if not v:
            return False   # no sufficient proof for negative under primary regime
        r = rd.point_sup(entry.witness)
        if r is None or not r["eligible"] or r["category"] != p["k"]:
            return False
        valid, exp = rd.api(entry.witness)
        return bool(valid)
    if tid in ("T4_MIN_INDEXED",):
        rows = rd.probe_cat(p["k"], 1, regions=regs)
        cur = (rows[0][1], rows[0][0]) if rows else None
        return cur == v
    if tid == "T7_TOP3":
        rows = rd.probe_cat(p["k"], 4, regions=regs)
        return tuple(sid for _, sid in rows[:3]) == v
    if tid == "T9_MIN_CERTIFIED":
        rows = rd.probe_cat(p["k"], 1, regions=regs)
        if not rows:
            return v is None
        if v is None or (rows[0][1], rows[0][0]) != (v[0], v[1]):
            return False
        valid, _ = rd.api(v[0])        # negative call equally proof-bearing (addendum 2)
        return bool(valid) == v[2]
    if tid == "T5_MIN_SCAN":
        return rd.cat_counter(p["k"], regions=regs) == entry.counters.get("cat_declared", entry.counters.get("cat"))
    if tid == "T6_ABSENT_OVERDUE":
        if v:
            return rd.inv_counter(p["u"]) == entry.counters.get("inv")
        return bool(rd.probe_inv_overdue(p["u"]))
    if tid == "T8_PATH4":
        if v:
            return all(rd.edge_exists(s, d) for s, d in (entry.witness or ()))
        return rd.graph_version() == entry.counters.get("graph")
    raise ValueError(tid)


def validate_c2(item, entry, rd):
    """Deliberately insufficient validator (S2 / empirical only)."""
    tid, p, v = item.template, item.params, entry.value
    if tid == "T1_EXIST_POINT":
        return validate_c1(item, entry, rd)
    if tid in ("T2_EXIST_ANY", "T4_MIN_INDEXED", "T5_MIN_SCAN", "T7_TOP3"):
        wit = entry.witness_rows or []
        for sid in wit:
            r = rd.point_sup(sid)
            if r is None or not r["eligible"] or r["category"] != p["k"]:
                return False
        if tid == "T2_EXIST_ANY":
            return bool(v) == bool(wit)
        return True     # misses phantoms
    if tid == "T6_ABSENT_OVERDUE":
        for iid in entry.witness_rows or []:   # previously seen invoices only (no RVC)
            r = rd.point_inv(iid)
            if r is not None and not r["paid"] and r["due_tick"] < rd.clock:
                return v is False
        return True
    if tid == "T8_PATH4":
        if v:
            return all(rd.edge_exists(s, d) for s, d in (entry.witness or ()))
        return True     # version check skipped
    if tid in API_TEMPLATES:
        # no API re-call (empirical only for T3/T9)
        if tid == "T3_EXIST_CERTIFIED":
            if not v:
                return False
            r = rd.point_sup(entry.witness)
            return r is not None and r["eligible"]
        rows = rd.probe_cat(p["k"], 1)
        cur = (rows[0][1], rows[0][0]) if rows else None
        return (cur is None and v is None) or (v is not None and cur == (v[0], v[1]))
    raise ValueError(tid)
