"""Budget-only preregistration amendments (Order 003-R3). DRAFT TOOLING: nothing here
changes the active manifest or the repository ledger by itself.

* `AMENDMENT_01` is the director-proposed budget redistribution (review 6143199344):
  B 3 h -> 10 h, F 10 h -> 0 h (dropped), stage caps sum 23.5 -> 20.5, plus
  `unallocated_hours: 3` (not spendable automatically). A, C, D+E, the 0.5 h reserve and
  the 24 h / 5 GB / $0 ceilings are unchanged.
* `apply_text` produces the proposed manifest TEXT by exact line replacement of the active
  manifest (formatting preserved), so the proposed SHA-256 is reproducible.
* `budget_only_diff` proves that two manifests differ only in the amendment's fields.
* `migrate_ledger` performs the proposed ledger transition, ONLY with explicit owner
  approval and director verification references, under the ledger lock: it checks the old
  hash, the budget-only diff, the arithmetic and that every stage's charged CPU fits its
  new cap; prior entries are carried over byte-identically; old/new hashes are recorded in
  `manifest_history`. No fresh ledger, no reset, no hidden rebind."""
import copy
import json
import re

AMENDMENT_01 = {
    "id": "E001A-AMENDMENT-01-BUDGET",
    "authority": "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-6143199344",
    "changes": {
        ("budget", "stages", "B_calibration", "cpu_hours_max"): (3, 10),
        ("budget", "stages", "F_sweep", "cpu_hours_max"): (10, 0),
        ("budget", "stage_caps_sum"): (23.5, 20.5),
        ("budget", "unallocated_hours"): (None, 3),
    },
    # exact line edits on the active manifest text (old line -> new line(s))
    "text_edits": [
        ("    B_calibration: {cpu_hours_max: 3}\n",
         "    B_calibration: {cpu_hours_max: 10}   # E001A-AMENDMENT-01 (budget only): was 3\n"),
        ("    F_sweep:       {cpu_hours_max: 10}\n",
         "    F_sweep:       {cpu_hours_max: 0}    # E001A-AMENDMENT-01: F dropped; was 10\n"),
        ("  stage_caps_sum: 23.5\n",
         "  stage_caps_sum: 20.5   # E001A-AMENDMENT-01: was 23.5\n"
         "  unallocated_hours: 3   # E001A-AMENDMENT-01: not spendable without a further decision\n"),
    ],
}


class AmendmentRefused(RuntimeError):
    pass


def apply_text(text, amendment=AMENDMENT_01):
    for old, new in amendment["text_edits"]:
        if text.count(old) != 1:
            raise AmendmentRefused(f"expected exactly one occurrence of {old!r}")
        text = text.replace(old, new)
    return text


def _get(d, path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def _canon(x):
    """Canonical comparable form (YAML may carry non-string keys, e.g. booleans)."""
    if isinstance(x, dict):
        return sorted(((repr(k), _canon(v)) for k, v in x.items()))
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    return repr(x)


def _strip(m):
    d = copy.deepcopy({k: v for k, v in m.items() if not k.startswith("_")})
    return d


def budget_only_diff(old_m, new_m, amendment=AMENDMENT_01):
    """Raise unless new_m == old_m with exactly the amendment's changes applied."""
    errs = []
    for path, (old, new) in amendment["changes"].items():
        if _get(old_m, path) != old:
            errs.append(f"old {'.'.join(path)} is {_get(old_m, path)!r}, expected {old!r}")
        if _get(new_m, path) != new:
            errs.append(f"new {'.'.join(path)} is {_get(new_m, path)!r}, expected {new!r}")
    a, b = _strip(old_m), _strip(new_m)
    for path in amendment["changes"]:
        for d in (a, b):
            node = d
            for k in path[:-1]:
                node = node.get(k, {})
            node.pop(path[-1], None)
    if _canon(a) != _canon(b):
        errs.append("manifests differ outside the amendment's budget fields")
    bud = new_m["budget"]
    caps = sum(v["cpu_hours_max"] for v in bud["stages"].values())
    if abs(caps - bud["stage_caps_sum"]) > 1e-9:
        errs.append(f"new stage caps sum {caps} != declared {bud['stage_caps_sum']}")
    if abs(caps + bud["reserve_hours"] + bud.get("unallocated_hours", 0) - bud["cpu_hours_total_max"]) > 1e-9:
        errs.append("new caps + reserve + unallocated != total")
    for k in ("cpu_hours_total_max", "reserve_hours", "spend_usd", "network_calls", "llm_calls"):
        if old_m["budget"][k] != bud[k]:
            errs.append(f"budget.{k} changed")
    if old_m["budget"]["artifacts"] != bud["artifacts"]:
        errs.append("artifact caps changed")
    if errs:
        raise AmendmentRefused("; ".join(errs))
    return True


REVIEW_RE = re.compile(r"^https://github\.com/purushpsm147/EpistemicDB/(pull/\d+#pullrequestreview-\d+|(issues|pull)/\d+#issuecomment-\d+)$")
OWNER_APPROVAL_01 = "https://github.com/purushpsm147/EpistemicDB/pull/8#issuecomment-7331769835"


def migrate_ledger(ledger_path, old_m, new_m, owner_approval, director_verification, amendment=AMENDMENT_01):
    """Proposed ledger transition old manifest -> amended manifest (see module docstring)."""
    from . import budget as B
    for ref, what in ((owner_approval, "owner approval"), (director_verification, "director verification")):
        if not isinstance(ref, str) or not REVIEW_RE.match(ref):
            raise AmendmentRefused(f"{what} must be an exact GitHub review/comment URL of this repository")
    budget_only_diff(old_m, new_m, amendment)
    with B.ledger_lock(ledger_path):
        led = B.Ledger(old_m, ledger_path)            # fresh read under the lock; refuses a foreign ledger
        before = json.dumps(led.d["entries"], sort_keys=True)
        for stage in B.STAGE_BUDGET_KEY:
            used = led.used(stage)
            if used > B.stage_cap_seconds(new_m, stage) + 1e-9:
                raise AmendmentRefused(f"{stage} already charged {used:.3f}s, above its amended cap")
        total = led.total_used()
        if total > new_m["budget"]["cpu_hours_total_max"] * 3600.0 - B.RESERVE_CPU_S:
            raise AmendmentRefused("total charged CPU exceeds the amended spendable total")
        led.d.setdefault("manifest_history", []).append({
            "old_manifest_sha256": old_m["_sha256"], "new_manifest_sha256": new_m["_sha256"],
            "amendment": amendment["id"], "owner_approval": owner_approval,
            "director_verification": director_verification,
            "charged_cpu_s_at_migration": round(total, 6), "entries_carried": len(led.d["entries"])})
        led.d["manifest_sha256"] = new_m["_sha256"]
        if json.dumps(led.d["entries"], sort_keys=True) != before:
            raise AmendmentRefused("prior charges changed during migration")
        led.save()
    return led.d["manifest_history"][-1]
