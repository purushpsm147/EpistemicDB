"""Stage B event-rate calibration (protocol §3.6): bisect r_mat to hit p_material,
then r_f to hit p_immaterial, on the 20 development worlds, counting only
oracle-labelled material changes. Gated; never touches held-out seeds."""
from . import oracle_b
from .engine import Ledger, Reader, _repr_O
from . import templates as T
from .world import generate


def _O_canon(w, item, t, m):
    rd = Reader(w, t, Ledger(), m["access_cost_qcu"], item, type("Q", (), {"idx": 0, "gaps": {}})(), 1, m["read_ticks"])
    d = T.derive(item, rd)
    return _repr_O(d.O, "canon")


def measure(w, m):
    """Per reuse interval (consecutive requests on an item): P(material), P(O changed and c unchanged).
    Uses oracle B for truth (label), never a policy's view."""
    by_item = {}
    for r in w.requests:
        by_item.setdefault(r.item_id, []).append(r.tick)
    items = {it.item_id: it for it in w.items}
    n = mat = imm = 0
    for iid, ticks in by_item.items():
        it = items[iid]
        for a, b in zip(ticks, ticks[1:]):
            n += 1
            ca, cb = oracle_b.value_at(w, it, a), oracle_b.value_at(w, it, b)
            if ca != cb:
                mat += 1
            elif _O_canon(w, it, a, m) != _O_canon(w, it, b, m):
                imm += 1
    return (mat / n if n else 0.0), (imm / n if n else 0.0)


def calibrate_cell(m, cell_id, worlds=20, max_iter=12, tol=0.20, sizes=None):
    tg = m["cells"][cell_id]["targets"]

    def avg(rates):
        pm = pi = 0.0
        for i in range(worlds):
            w = generate(m, cell_id, "dev", i, "dev-public", rates=rates, sizes=sizes)
            a, b = measure(w, m)
            pm += a / worlds
            pi += b / worlds
        return pm, pi

    def bisect(key, target, rates, which):
        lo, hi = 0.0, 1.0
        for _ in range(max_iter):
            mid = (lo + hi) / 2
            r = dict(rates, **{key: mid})
            if key == "r_f":
                r["r_nonf"] = mid
            val = avg(r)[which]
            if abs(val - target) <= tol * target:
                return mid, val
            lo, hi = (mid, hi) if val < target else (lo, mid)
        return None, None

    r_mat, got_m = bisect("r_mat", tg["p_material"], {"r_mat": 0.0, "r_f": 0.0, "r_nonf": 0.0}, 0)
    if r_mat is None:
        return {"status": "failed", "stage": "r_mat"}
    r_f, got_i = bisect("r_f", tg["p_immaterial"], {"r_mat": r_mat, "r_f": 0.0, "r_nonf": 0.0}, 1)
    if r_f is None:
        return {"status": "failed", "stage": "r_f"}
    sig = lambda x: float(f"{x:.3g}")
    return {"status": "ok", "r_mat": sig(r_mat), "r_f": sig(r_f), "r_nonf": sig(r_f),
            "measured": {"p_material": got_m, "p_immaterial": got_i}}
