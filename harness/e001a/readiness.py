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


def require(stage, m, path=None):
    from . import budget as B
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
    if rec.get("status") != "approved":
        errs.append("status is not 'approved'")
    if "pullrequestreview-" not in str(rec.get("authorized_by", "")):
        errs.append("authorized_by is not a director review")
    if rec.get("stage") != stage:
        errs.append("stage mismatch")
    if rec.get("manifest_sha256") != m["_sha256"]:
        errs.append("manifest mismatch")
    if rec.get("code_sha256") != code_sha256():
        errs.append("code (head) mismatch")
    refs = rec.get("references", {})
    if refs.get("original_stage_a_run") != ORIGINAL_A_RUN or refs.get("original_stage_a_result") != "FAIL":
        errs.append("must reference the original Stage A FAIL")
    if refs.get("supplementary_check") != "S1_detector_sensitivity_fixture":
        errs.append("must reference S1")
    proj = rec.get("conservative_projection_s")
    if not isinstance(proj, (int, float)) or proj > B.stage_cap_seconds(m, stage):
        errs.append("conservative projection missing or over the stage cap")
    if errs:
        raise ReadinessRefused(f"{stage}: " + "; ".join(errs))
    return rec
