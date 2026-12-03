"""Budget-only preregistration amendments (Order 003-R3). AMENDMENT_01 was ENACTED under
Order 003-R5 (PR #8 comment 7345219643) by `enact_01`; the remaining tooling (apply/revert,
diff check, migration, proposal builder) is kept so the enacted state stays re-verifiable.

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
  new cap; prior entries are carried over with identical serialized values (compared as
  canonical JSON, not raw file bytes); old/new hashes are recorded in `manifest_history`.
  No fresh ledger, no reset, no hidden rebind.

Order 003-R4 (review 6144518290): migration requires EXACTLY the owner approval
(OWNER_APPROVAL_01) and EXACTLY the director's verification of this amendment
(DIRECTOR_VERIFICATION_01), EXACTLY the old and new manifest SHA-256 (OLD_SHA256_01,
NEW_SHA256_01), and no unreconciled ledger entry (checked under the lock, so a watchdog
cannot reconcile a run against the old hash after the rebind)."""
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


def revert_text(text, amendment=AMENDMENT_01):
    """Exact inverse of apply_text: reconstructs the pre-amendment manifest text from the
    enacted manifest (used to re-verify OLD_SHA256_01 after enactment)."""
    for old, new in amendment["text_edits"]:
        if text.count(new) != 1:
            raise AmendmentRefused(f"expected exactly one occurrence of {new!r}")
        text = text.replace(new, old)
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
DIRECTOR_VERIFICATION_01 = "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-6144518290"
OLD_SHA256_01 = "3cb015cbf088f32402f9113debf55b168c7e9739a8890d51cf6a642f87d65549"
NEW_SHA256_01 = "23b81d5933ab211e6d883c18f40c903d852b4cc40bb84056edcef7f3eddf579d"
PLANNING_TARGET_B_S_01 = 7 * 3600.0      # owner approval: advisory planning target, NOT a stop rule


def planning_target(m, stage):
    """The advisory B planning target applies only under the enacted amendment's manifest."""
    return PLANNING_TARGET_B_S_01 if stage == "B_calibration" and m.get("_sha256") == NEW_SHA256_01 else None


def migrate_ledger(ledger_path, old_m, new_m, owner_approval, director_verification, amendment=AMENDMENT_01):
    """Proposed ledger transition old manifest -> amended manifest (see module docstring)."""
    from . import budget as B
    if owner_approval != OWNER_APPROVAL_01:
        raise AmendmentRefused("owner approval must be exactly OWNER_APPROVAL_01")
    if director_verification != DIRECTOR_VERIFICATION_01:
        raise AmendmentRefused("director verification must be exactly DIRECTOR_VERIFICATION_01")
    if old_m.get("_sha256") != OLD_SHA256_01 or new_m.get("_sha256") != NEW_SHA256_01:
        raise AmendmentRefused("old/new manifest SHA-256 do not match the amendment's bound hashes")
    budget_only_diff(old_m, new_m, amendment)
    with B.ledger_lock(ledger_path):
        led = B.Ledger(old_m, ledger_path)            # fresh read under the lock; refuses a foreign ledger
        pending = [e["run_id"] for e in led.d["entries"] if e.get("cpu_external") is None]
        if pending:
            raise AmendmentRefused(f"unreconciled external charge for runs {pending}; reconcile before migrating")
        before = json.dumps(led.d["entries"], sort_keys=True)
        others = json.dumps({k: v for k, v in led.d.items() if k not in ("manifest_sha256", "manifest_history")},
                            sort_keys=True)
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
        if json.dumps({k: v for k, v in led.d.items() if k not in ("manifest_sha256", "manifest_history")},
                      sort_keys=True) != others:
            raise AmendmentRefused("ledger fields other than the hash/history changed")
        led.save()
    return led.d["manifest_history"][-1]


# ---------------------------------------------------------------- enacting patch proposal
PROTOCOL_PATH_REL = "docs/research/E001A_PROTOCOL.md"
PROTOCOL_12_2_EDITS = [
    ("| B | 3 |\n", "| B | 10 (E001A-AMENDMENT-01; was 3) |\n"),
    ("| F | 10 |\n", "| F | 0 (dropped by director decision, review 6143199344; was 10) |\n"),
    ("- The stage caps sum to 23.5 CPU-hours, within the 24-hour overall cap. The remaining 0.5 h is reserve for one "
     "re-run of a failed **development** stage only.\n",
     "- **E001A-AMENDMENT-01 (budget only; owner approval PR #8 comment 7331769835; director verification review "
     "6144518290).** The stage caps sum to 20.5 CPU-hours. The 0.5 h reserve is for one re-run of a failed "
     "**development** stage only. The remaining 3 h are **unallocated** and not spendable without a further decision. "
     "The 24-hour overall cap is unchanged. Stage B has a 10 h hard cap and a 7 h planning target; the planning "
     "target is advisory (budget trajectory reported at cell boundaries), not a stop criterion. (Before the "
     "amendment: B 3 h, F 10 h, caps sum 23.5 h.)\n"),
]


def apply_protocol_text(text):
    for old, new in PROTOCOL_12_2_EDITS:
        if text.count(old) != 1:
            raise AmendmentRefused(f"protocol: expected exactly one occurrence of {old[:40]!r}")
        text = text.replace(old, new)
    return text


def revert_protocol_text(text):
    for old, new in PROTOCOL_12_2_EDITS:
        if text.count(new) != 1:
            raise AmendmentRefused(f"protocol: expected exactly one occurrence of {new[:40]!r}")
        text = text.replace(new, old)
    return text


def pre_migration_ledger(enacted):
    """The pre-migration ledger content reconstructed from an enacted ledger dict: the last
    manifest_history record removed and the old hash restored (nothing else is ever changed
    by migrate_ledger, which itself verifies that)."""
    d = copy.deepcopy(enacted)
    hist = d.get("manifest_history") or []
    if not hist or hist[-1].get("new_manifest_sha256") != d.get("manifest_sha256"):
        raise AmendmentRefused("ledger carries no migration record for its current manifest")
    last = hist.pop()
    d["manifest_sha256"] = last["old_manifest_sha256"]
    if not hist:
        d.pop("manifest_history")
    return d


def enact_01(repo_root):
    """ENACT AMENDMENT_01 (Order 003-R5, PR #8 comment 7345219643). Precondition: the active
    manifest is exactly OLD_SHA256_01. The amended manifest text is produced by apply_text and
    must hash to NEW_SHA256_01; the repository ledger is migrated with the exact references
    under the lock (migrate_ledger) BEFORE any active file is replaced, so a refusal changes
    nothing; then the manifest and the protocol (section 12.2) are replaced atomically. All
    three files are committed together by the operator. Not repeatable: a second call refuses
    on the old-hash precondition."""
    import os
    import tempfile
    from . import manifest as M
    mpath = os.path.join(repo_root, "docs/research/e001a_manifest.yaml")
    ppath = os.path.join(repo_root, PROTOCOL_PATH_REL)
    lpath = os.path.join(repo_root, "harness/BUDGET_LEDGER.json")
    old_m = M.load(mpath)
    if old_m["_sha256"] != OLD_SHA256_01:
        raise AmendmentRefused("active manifest is not the pre-amendment manifest; refusing (already enacted?)")
    with open(mpath) as fh:
        mnew = apply_text(fh.read())
    with open(ppath) as fh:
        pnew = apply_protocol_text(fh.read())
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(d, "e001a_manifest.yaml")
        with open(tmp, "w") as fh:
            fh.write(mnew)
        new_m = M.load(tmp)
    if new_m["_sha256"] != NEW_SHA256_01:
        raise AmendmentRefused("amended manifest does not hash to NEW_SHA256_01")
    hist = migrate_ledger(lpath, old_m, new_m, OWNER_APPROVAL_01, DIRECTOR_VERIFICATION_01)
    for path, text in ((mpath, mnew), (ppath, pnew)):
        with open(path + ".tmp", "w") as fh:
            fh.write(text)
        os.replace(path + ".tmp", path)
    return {"old_manifest_sha256": OLD_SHA256_01, "new_manifest_sha256": NEW_SHA256_01, "migration": hist}


def build_enacting_patch(repo_root, outdir):
    """Write the reviewable enacting-patch PROPOSAL (nothing active is modified):
    manifest.diff, E001A_PROTOCOL.diff, the full proposed manifest, and the proposed migrated
    ledger (migrate_ledger applied to a COPY of the repository ledger with the exact bound
    references and hashes). Deterministic: rerunning reproduces identical files."""
    import difflib
    import os
    import shutil
    from . import manifest as M
    os.makedirs(outdir, exist_ok=True)
    mpath = os.path.join(repo_root, "docs/research/e001a_manifest.yaml")
    ppath = os.path.join(repo_root, PROTOCOL_PATH_REL)
    with open(mpath) as fh:
        mold = fh.read()
    with open(ppath) as fh:
        pold = fh.read()
    mnew, pnew = apply_text(mold), apply_protocol_text(pold)

    def udiff(a, b, name):
        return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), f"a/{name}", f"b/{name}"))
    out = {}
    out["manifest.diff"] = udiff(mold, mnew, "docs/research/e001a_manifest.yaml")
    out["E001A_PROTOCOL.diff"] = udiff(pold, pnew, PROTOCOL_PATH_REL)
    out["e001a_manifest.PROPOSED.yaml"] = mnew
    for name, text in out.items():
        with open(os.path.join(outdir, name), "w") as fh:
            fh.write(text)
    new_m = M.load(os.path.join(outdir, "e001a_manifest.PROPOSED.yaml"))
    old_m = M.load(mpath)
    lp = os.path.join(outdir, "BUDGET_LEDGER.migrated.PROPOSED.json")
    shutil.copy(os.path.join(repo_root, "harness/BUDGET_LEDGER.json"), lp)
    hist = migrate_ledger(lp, old_m, new_m, OWNER_APPROVAL_01, DIRECTOR_VERIFICATION_01)
    lock = lp + ".lock"
    if os.path.exists(lock):
        os.remove(lock)
    return {"proposed_manifest_sha256": new_m["_sha256"], "migration": hist}
