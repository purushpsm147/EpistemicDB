"""Stage readiness records (Order 003-R2 item 1). A readiness record is NOT a gate
opening: gates.require still needs a director-authorized STAGE_GATES.json change. It is a
separate, fail-closed, director-approved authority that replaces the old `pilot.passed`
flag (which stays False for the original Stage A FAIL and is never overwritten).

A record is valid for one stage only if ALL hold:
- status == "approved" and authorized_by is a director review URL;
- stage matches; manifest_sha256 equals the loaded manifest;
- code_sha256 equals the SHA-256 of the current e001a/*.py sources (head-bound);
- references include the original Stage A run (FAIL) and the S1 supplementary check;
- the recorded conservative projection for the stage is within that stage's cap.
Anything else (missing file, unreadable, mismatch) refuses."""
import glob
import hashlib
import json
import os

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
READINESS_PATH = os.path.join(HARNESS, "READINESS.json")
ORIGINAL_A_RUN = "stageA_2026-12-01"


class ReadinessRefused(RuntimeError):
    pass


def code_sha256():
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(HARNESS, "e001a", "*.py"))):
        h.update(os.path.basename(p).encode())
        with open(p, "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()


REPO, PR = "purushpsm147/EpistemicDB", 8
REVIEW_URL = "https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-{}"
HEX40 = set("0123456789abcdef")


def _num_ok(x):
    import math
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def require(stage, m, path=None, gates_path=None):
    """Fail-closed validation (Order 003-R3 correction 1). The authority is an explicit,
    checked-in, director-controlled record plus an exact review reference that the stage's
    gate entry repeats; no claim of cryptographic identity is made, and no network is used
    during runs. Any schema error refuses (never an unhandled exception)."""
    try:
        return _require(stage, m, path, gates_path)
    except ReadinessRefused:
        raise
    except Exception as e:                       # malformed record: refuse safely
        raise ReadinessRefused(f"{stage}: malformed readiness record ({type(e).__name__})") from None


def _require(stage, m, path, gates_path):
    from . import budget as B, gates as GT
    path = path or READINESS_PATH
    try:
        with open(path) as fh:
            recs = json.load(fh)
    except (OSError, ValueError) as e:
        raise ReadinessRefused(f"no valid readiness record ({e}); fail closed") from None
    rec = recs.get(stage) if isinstance(recs, dict) else None
    if not isinstance(rec, dict):
        raise ReadinessRefused(f"no readiness record for {stage}")
    errs = []
    rid = rec.get("review_id")
    if not (isinstance(rid, int) and not isinstance(rid, bool) and rid > 0):
        errs.append("review_id must be a positive integer")
    if rec.get("authorized_by") != REVIEW_URL.format(rid):
        errs.append("authorized_by must be exactly the director review URL for review_id on this repo/PR")
    if rec.get("repo") != REPO or rec.get("pr") != PR or isinstance(rec.get("pr"), bool):
        errs.append("wrong repository or PR")
    head = rec.get("reviewed_head")
    if not (isinstance(head, str) and len(head) == 40 and set(head) <= HEX40):
        errs.append("reviewed_head must be a 40-hex commit id")
    if rec.get("status") != "approved":
        errs.append("status is not 'approved'")
    if rec.get("stage") != stage:
        errs.append("stage mismatch")
    if rec.get("manifest_sha256") != m["_sha256"]:
        errs.append("manifest mismatch")
    if rec.get("code_sha256") != code_sha256():
        errs.append("code (head) mismatch")
    refs = rec.get("references")
    refs = refs if isinstance(refs, dict) else {}
    if refs.get("original_stage_a_run") != ORIGINAL_A_RUN or refs.get("original_stage_a_result") != "FAIL":
        errs.append("must reference the original Stage A FAIL")
    if refs.get("supplementary_check") != "S1_detector_sensitivity_fixture":
        errs.append("must reference S1")
    proj = rec.get("conservative_projection_s")
    if not _num_ok(proj):
        errs.append("conservative projection must be a finite positive number (not bool/NaN/inf/<=0)")
    elif proj > B.stage_cap_seconds(m, stage):
        errs.append("conservative projection over the stage cap")
    allg = GT.load_from(gates_path) if gates_path else GT.load()
    gate = allg.get(stage, {}) if isinstance(allg, dict) else {}
    gate = gate if isinstance(gate, dict) else {}
    # Order 003-R4: the gate entry repeats the full binding of the record (no cryptographic
    # identity is claimed; both are checked-in, director-controlled files)
    for gk, rv in (("readiness_review_id", rid), ("reviewed_head", head), ("code_sha256", rec.get("code_sha256")),
                   ("manifest_sha256", rec.get("manifest_sha256")), ("authorized_by", rec.get("authorized_by"))):
        if gate.get(gk) != rv or gate.get(gk) in (None, ""):
            errs.append(f"stage gate {gk} does not match the readiness record")
    if errs:
        raise ReadinessRefused(f"{stage}: " + "; ".join(errs))
    return rec
