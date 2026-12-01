"""Order 003-R2 calibration-path profiling (prespecified in PLAN.md). Synthetic only.
usage: python3 q1_calib.py HARNESS_DIR OUT_JSON"""
import json, os, resource, sys, tempfile, time
harness, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, harness)
from e001a import manifest as M, world as W, runner as R, calibrate as C, attribution as AT, budget as B

os.environ.pop("E001A_RUN_ID_FILE", None)   # temp-ledger StageRun below must not register with the watchdog
m = M.load(M.DEFAULT_PATH)
T0 = time.monotonic()
RATES = {"low": {"r_mat": 0.05, "r_f": 0.2, "r_nonf": 0.2}, "high": {"r_mat": 1.0, "r_f": 1.0, "r_nonf": 1.0}}
TINY = dict(ticks=200, suppliers=120, categories=3, invoices=150, customers=10, nodes=60, communities=10,
            edges=200, items=12, requests=60)


def sc():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def kc():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


res = {"runs": [], "equivalence": {}, "code": harness}
for cell in ("P07", "P09", "P12"):
    for rname, rates in RATES.items():
        for idx in (0, 1):
            x = {"cell": cell, "rates": rname, "index": idx}
            cache = {}
            t = sc(); w0 = W.generate(m, cell, "profile", idx, "profile-003R2", rates=rates, base_cache=cache)
            x["gen_full_cpu"] = sc() - t
            t = sc(); w = W.generate(m, cell, "profile", idx, "profile-003R2", rates=rates, base_cache=cache)
            x["gen_cached_cpu"] = sc() - t
            x["state_equal"] = W.world_state_digest(w) == W.world_state_digest(w0)
            del w0
            # decomposition (same steps as measure_full, optimized path)
            qs = [{"qid": f"{r.idx}", "item_id": r.item_id, "t": r.tick, "principal": r.principal} for r in w.requests]
            k = kc(); orc = R.run_oracles(w, qs); x["labels_oracle_children_cpu"] = kc() - k
            items = {it.item_id: it for it in w.items}
            prev, material, ocache, n_O = {}, [], {}, 0
            t = sc()
            for r in w.requests:
                if r.item_id in prev:
                    pidx, ptick = prev[r.item_id]
                    it = items[r.item_id]
                    if R._canon(orc[f"{pidx}"][0]) != R._canon(orc[f"{r.idx}"][0]):
                        material.append((it, ptick, r.tick))
                    else:
                        for tt in (ptick, r.tick):
                            if (it.item_id, tt) not in ocache:
                                ocache[(it.item_id, tt)] = C._O_canon(w, it, tt, m)
                                n_O += 1
                prev[r.item_id] = (r.idx, r.tick)
            x["O_derivations"], x["O_cpu"] = n_O, sc() - t
            x["requests"], x["material"] = len(w.requests), len(material)
            t = sc(); idx_ = AT.domain_index(AT.event_effects(w)); x["effect_replay_cpu"] = sc() - t
            plans = [(it, a, b, AT.plan_ticks(it, a, b, idx_)) for it, a, b in material]
            x["planned_bound"] = sum(2 + 2 * len(AT.effect_ticks(it, a, b, idx_)) for it, a, b in material)
            by_item = {}
            for r in w.requests:
                by_item.setdefault(r.item_id, []).append(r.tick)
            x["apriori_bound"] = sum(2 * (len(ts) - 1) + 2 * len(AT.effect_ticks(items[i], ts[0], ts[-1], idx_))
                                     for i, ts in by_item.items() if len(ts) > 1)
            x["effect_ticks_total"] = len({(key, tt) for key, lst in idx_.items() for tt, _ in lst})
            batch = {}
            for it, a, b, ticks in plans:
                for tt in ticks:
                    batch[f"v|{it.item_id}|{tt}"] = {"qid": f"v|{it.item_id}|{tt}", "item_id": it.item_id, "t": tt, "principal": "p0"}
            x["attribution_queries"] = len(batch)
            if batch:
                k = kc(); R.run_oracles(w, list(batch.values())); x["attr_oracle_children_cpu"] = kc() - k
            else:
                x["attr_oracle_children_cpu"] = 0.0
            # faithful total through measure_full itself
            t, k = sc(), kc(); f = C.measure_full(w, m)
            x["measure_full_self_cpu"], x["measure_full_children_cpu"] = sc() - t, kc() - k
            x["measure_full"] = f
            x["counts_consistent"] = (f["material"] == len(material)
                                      and (f["attribution_queries"] == len(batch) or not f["attribution_scope"]))
            res["runs"].append(x)
            del w
# ledger/IO overhead
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "l.json"); B.Ledger.bootstrap(p, m)
    sr = B.StageRun(m, "A_pilot_smoke", d, ledger_path=p, run_id="io")
    t = sc()
    for _ in range(200):
        sr._checkpoint()
    res["checkpoint_cpu_each"] = (sc() - t) / 200
    sr.close()
# equivalence (last; only with >= 60 s of wall remaining)
cases = [("P07", "low", None), ("P09", "low", None), ("P09", "high", TINY)]
for cell, rname, sz in cases:
    key = f"{cell}-{rname}-{'tiny' if sz else 'full'}"
    if time.monotonic() - T0 > 280 - 60:
        res["equivalence"][key] = "not run: budget"
        continue
    w = W.generate(m, cell, "profile", 0, "profile-003R2", rates=RATES[rname], sizes=sz)
    t, k = sc(), kc()
    fa = C.measure_full(w, m)
    fr = C.measure_full(w, m, reference=True)
    res["equivalence"][key] = {"equal": all(fa[kk] == fr[kk] for kk in fr if kk != "attribution_queries"),
                               "fast": fa, "reference": fr, "cpu_self": sc() - t, "cpu_children": kc() - k}
res["wall_s"] = time.monotonic() - T0
res["self_cpu"], res["children_cpu"] = sc(), kc()
with open(out, "w") as fh:
    json.dump(res, fh, indent=1, sort_keys=True, default=str)
print(json.dumps({"wall": res["wall_s"], "cpu": res["self_cpu"] + res["children_cpu"],
                  "equivalence": {k: (v if isinstance(v, str) else v["equal"]) for k, v in res["equivalence"].items()}}))
