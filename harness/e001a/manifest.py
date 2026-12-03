"""Manifest loading and deterministic cross-reference checks (protocol Appendix B;
binding addendum item 5: G03 must implement deterministic manifest cross-reference
checks and stop on unresolvable ambiguity before unsealing)."""
import hashlib
import os

import yaml

from .seeds import is_valid_commitment

DEFAULT_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "research", "e001a_manifest.yaml")

REUSE_POLICIES = ("B1", "B1a", "B2", "B3", "B4L", "B5", "B6", "C1", "C1i", "C2", "C3")
ALL_POLICIES = ("B0", "B0f", "B1", "B1a", "B2", "B3", "B4L", "B5", "B6",
                "C1", "C1i", "C2", "C3", "NC1", "NC2")
PRIMARY_H1 = ("P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08")
EXPECTED_CELLS = PRIMARY_H1 + ("P09", "P10", "P10c", "P11", "P11c", "P12")


class ManifestError(Exception):
    pass


def load(path: str = DEFAULT_PATH):
    path = os.path.abspath(path)
    with open(path, "rb") as fh:
        raw = fh.read()
    data = yaml.safe_load(raw)
    data["_sha256"] = hashlib.sha256(raw).hexdigest()
    data["_path"] = path
    return data


def policy_configs(m):
    """Yield (policy_id, config_index, config_dict) in manifest order."""
    for group in ("baselines", "candidates", "negative_controls"):
        for pid, spec in m["policies"][group].items():
            for i, cfg in enumerate(spec["configs"]):
                yield pid, i, dict(cfg or {})


def cell_templates(m, cell_id):
    t = m["cells"][cell_id]["templates"]
    if t == "all":
        return list(m["templates"].keys())
    return list(t)


def check(m):
    """Return a sorted list of human-readable cross-reference errors (empty == OK)."""
    errs = []

    def need(cond, msg):
        if not cond:
            errs.append(msg)

    # cells
    need(tuple(m["cells"].keys()) == EXPECTED_CELLS, f"cells must be exactly {EXPECTED_CELLS}")
    tmpl = set(m["templates"])
    for cid, c in m["cells"].items():
        ts = c["templates"]
        if ts != "all":
            for t in ts:
                need(t in tmpl, f"cell {cid}: unknown template {t}")
        tg = c.get("targets", {})
        need(0 <= tg.get("p_material", -1) <= 1, f"cell {cid}: p_material missing/out of range")
        need(0 <= tg.get("p_immaterial", -1) <= 1, f"cell {cid}: p_immaterial missing/out of range")
    for ctl, parent in (("P10c", "P10"), ("P11c", "P11")):
        need(m["cells"][ctl].get("seeds_paired_with") == parent, f"{ctl} must pair with {parent}")
    need(m["seeds"]["canonical_parent_cell"].get("P10c") == "P10", "canonical parent P10c->P10")
    need(m["seeds"]["canonical_parent_cell"].get("P11c") == "P11", "canonical parent P11c->P11")

    # templates reference known sources
    srcs = {"S_rel.suppliers", "S_rel.invoices", "S_api", "S_graph"}
    for tid, t in m["templates"].items():
        for s in t.get("allowed", []) + t.get("broad", []):
            need(s in srcs, f"template {tid}: unknown source {s}")
        need(set(t.get("allowed", [])) <= set(t.get("broad", [])), f"template {tid}: allowed ⊄ broad")

    # policies and configs
    pids = [p for g in ("baselines", "candidates", "negative_controls") for p in m["policies"][g]]
    need(tuple(pids) == ALL_POLICIES, f"policies must be exactly {ALL_POLICIES}")
    n_cfg = sum(1 for _ in policy_configs(m))
    need(n_cfg == 29, f"expected 29 dev configs, found {n_cfg}")
    need(m["policies"]["counts"] == {"policies": 15, "dev_configs": 29}, "policies.counts must be 15/29")
    for pid, spec in m["policies"]["baselines"].items():
        need(len(spec["configs"]) <= 8, f"{pid}: more than 8 configs")

    # addendum 3: charged expiry for every reuse policy
    rf = m["receipt_fields"]
    need(set(rf) == set(REUSE_POLICIES), f"receipt_fields must cover exactly {REUSE_POLICIES}")
    for pid in REUSE_POLICIES:
        fields = rf.get(pid, [])
        fields = fields if isinstance(fields, list) else [fields]
        need("expiry_tick" in fields, f"receipt_fields.{pid} must include charged expiry_tick")

    # seeds / commitment
    need(is_valid_commitment(str(m["seeds"]["heldout"]["salt_sha256"])),
         "seeds.heldout.salt_sha256 must be a 64-lowercase-hex owner commitment")
    need(m["seeds"]["heldout"]["indices"] == [0, 59], "held-out indices must be [0, 59]")
    need(m["seeds"]["heldout"]["escalation"] == "none", "held-out escalation must be none")
    need(m["seeds"]["dev"]["indices"] == [0, 19], "dev indices must be [0, 19]")

    # safety / utility / analysis numbers (frozen)
    s = m["safety"]
    need(s["s2_screen"]["world_fails_if_unsafe_per_served_reuse_gt"] == 0.01, "S2 world failure threshold 0.01")
    need(s["s2_screen"]["cp_upper_max"] == 0.10, "S2 CP max 0.10")
    need(s["s2_screen"]["min_evidence_worlds"] == 50, "S2 min evidence 50")
    u = m["utility"]
    need(u["correct_authorized_rate_margin_pp"] == 0.5 and u["unwarranted_abstention_margin_pp"] == 0.5,
         "utility margins 0.5pp")
    a = m["analysis"]
    need(tuple(a["primary_h1_cells"]) == PRIMARY_H1, "primary H1 cells P01-P08")
    need(a["min_relative_saving"] == 0.10, "min relative saving 0.10")
    need(a["multiplicity"]["family_size"] == 8 and abs(a["multiplicity"]["one_sided_level"] - 0.99375) < 1e-12,
         "Bonferroni 8 / 0.99375")
    need(a["s2_family"]["dev_selection"]["min_evidence_worlds_of_20"] == 17, "S2 dev filter 17/20")

    # budget
    b = m["budget"]
    caps = sum(v["cpu_hours_max"] for v in b["stages"].values())
    need(abs(caps - b["stage_caps_sum"]) < 1e-9, f"stage caps sum {caps} != declared {b['stage_caps_sum']}")
    need(b["cpu_hours_total_max"] == 24 and b["spend_usd"] == 0 and b["network_calls"] == 0 and b["llm_calls"] == 0,
         "budget caps 24h/$0/no network/no LLM")
    need(b["artifacts"]["compressed_gb_max"] == 5, "artifact cap 5 GB")
    unalloc = b.get("unallocated_hours", 0.0)
    need(isinstance(unalloc, (int, float)) and not isinstance(unalloc, bool) and unalloc >= 0,
         "unallocated_hours must be a non-negative number")
    need(abs(b["stage_caps_sum"] + b["reserve_hours"] + unalloc - b["cpu_hours_total_max"]) < 1e-9
         if "unallocated_hours" in b else b["stage_caps_sum"] + b["reserve_hours"] <= b["cpu_hours_total_max"] + 1e-9,
         "stage caps + reserve (+ unallocated) must account for the 24 h total")

    # calibration status is reported, not an error, before Stage B
    return sorted(errs)


def calibrated(m) -> bool:
    return isinstance(m.get("calibrated_rates"), dict)
