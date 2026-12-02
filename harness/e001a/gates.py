"""Execution gates. Every stage that executes manifest-seeded worlds is refused
unless explicitly opened in STAGE_GATES.json by a director-authorized change
(Order 003: no pilot/calibration until errata head verification; no held-out or
sweep until a G04 order). Default: everything closed."""
import json
import os

GATES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "STAGE_GATES.json")
STAGES = ("A_pilot_smoke", "B_calibration", "C_dev_tuning", "D_heldout", "F_sweep")


class GateClosed(PermissionError):
    pass


def load_from(path):
    with open(path) as fh:
        return json.load(fh)


def load():
    if not os.path.exists(GATES_PATH):
        return {s: {"open": False} for s in STAGES}
    with open(GATES_PATH) as fh:
        return json.load(fh)


def require(stage, manifest_sha256):
    g = load().get(stage, {"open": False})
    if not g.get("open"):
        raise GateClosed(f"stage {stage} is closed (see {GATES_PATH}); director authorization required")
    if g.get("manifest_sha256") and g["manifest_sha256"] != manifest_sha256:
        raise GateClosed(f"stage {stage} was opened for a different manifest hash")
    return g
