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


def require(stage, manifest_sha256, gates=None):
    """Open only if the entry is a dict with `open` exactly the boolean True and a NON-EMPTY
    `manifest_sha256` equal to the executing manifest (Order 003-R4). Fail closed otherwise."""
    allg = load() if gates is None else gates
    g = allg.get(stage) if isinstance(allg, dict) else None
    if not isinstance(g, dict) or g.get("open") is not True:
        raise GateClosed(f"stage {stage} is closed (see {GATES_PATH}); director authorization required")
    mh = g.get("manifest_sha256")
    if not isinstance(mh, str) or not mh:
        raise GateClosed(f"stage {stage} is open but carries no manifest hash (fail closed)")
    if mh != manifest_sha256:
        raise GateClosed(f"stage {stage} was opened for a different manifest hash")
    return g
