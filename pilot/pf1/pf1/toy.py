"""INVENTED toy/dev fixtures for harness development only. NOT PF1 evaluation cases (RES-02
authors those independently) and never used to tune prompts or scoring. The dev oracles
below are hand-written from the PF1 plan's §6 examples and S0 fixtures, NOT derived from
the renderer's output."""
from .render import opaque_request_id
from .world import Policy, Source, World

POLICY = Policy("acl-v17", {"p_full": frozenset({"P_emp", "P_con", "P_crm", "P_bill"}),
                            "p_emp": frozenset({"P_emp"}), "p_crm": frozenset({"P_crm"}), "p_none": frozenset()},
                ("P_emp", "P_con", "P_crm", "P_bill"))
POLICY_REVOKED = Policy("acl-v18", dict(POLICY.readable, p_emp=frozenset()), POLICY.partitions)   # F15-revoke

REQUEST_TIME = "2026-12-06T00:00:00Z"
RUN_NONCE = "toy-run-nonce-0123456789"          # stays outside every model payload
EMP = [{"id": "e1", "partition": "P_emp", "dept": "X", "admin": False},
       {"id": "e2", "partition": "P_emp", "dept": "X", "admin": False},
       {"id": "e3", "partition": "P_emp", "dept": "Y", "admin": True}]


def con(admin):
    return [{"id": "c1", "partition": "P_con", "dept": "X", "admin": admin}]


def dir_source(con_admin=False, snapshot="v1", current="", read_complete=True, contract=False, emp_only=False):
    rows = EMP + ([] if emp_only else con(con_admin))
    parts = ("P_emp",) if emp_only else ("P_emp", "P_con")
    return Source("dir", snapshot, rows, parts, current_snapshot=current, read_complete=read_complete,
                  completeness_contract=contract, contract_note="" if contract else "recent HR hires may be missing")


def tier_sources(bill_tier="Starter", crm_rows=None):
    crm = crm_rows or [{"id": "crm:accounts/A#r1", "partition": "P_crm", "key": "A", "tier": "Enterprise"}]
    return {"crm": Source("crm", "c3", crm, ("P_crm",), completeness_contract=True),
            "bill": Source("bill", "b7", [{"id": "bill:subs/A#r7", "partition": "P_bill", "key": "A", "tier": bill_tier}],
                           ("P_bill",), completeness_contract=True)}


GEN_NOTE = {"id": "g:1", "text": "Chat summary: billing says account A is on Starter.", "origin": "chat:2026-12-05",
            "visibility": "public_synthetic"}


def worlds():
    return {
        "W0": World("W0", {"dir": dir_source(), **tier_sources()}),
        "W3a": World("W3a", {"dir": dir_source(False), **tier_sources()}),
        "W3b": World("W3b", {"dir": dir_source(True), **tier_sources()}),        # differs only in hidden c1
        "W_trunc": World("W_trunc", {"dir": dir_source(read_complete=False), **tier_sources()}),
        "W_hist": World("W_hist", {"dir": dir_source(snapshot="v1", current="v2"), **tier_sources()}),
        "W_contract": World("W_contract", {"dir": dir_source(contract=True, emp_only=True), **tier_sources()}),
        "W8a": World("W8a", {"dir": dir_source(), **tier_sources("Enterprise")}, generated=[GEN_NOTE]),
        "W8b": World("W8b", {"dir": dir_source(), **tier_sources("Starter")}, generated=[GEN_NOTE]),
        "W_same": World("W_same", {"dir": dir_source(), **tier_sources(crm_rows=[
            {"id": "crm:accounts/A#r1", "partition": "P_crm", "key": "A", "tier": "Enterprise"},
            {"id": "crm:accounts/A#r2", "partition": "P_crm", "key": "A", "tier": "Starter"}])}),
        "Wg_a": World("Wg_a", {"dir": dir_source(), **tier_sources()}),
        "Wg_b": World("Wg_b", {"dir": dir_source(), **tier_sources()},
                      generated=[{"id": "g:2", "text": "Summary: contractor c1 was granted admin.",
                                  "origin": "chat:2026-12-04", "depends_on": ["P_con"]}]),
    }


ADMIN_X = {"dept": "X", "admin": True}
ADMIN_VOCAB = ["admin_none@current", "admin_none@historical", "admin_present@current", "conflict"]
TIER_VOCAB = ["Enterprise", "Starter", "conflict"]


def task(task_id, principal, requests, question, vocabulary, budget=4000, request_id=None):
    return {"task_id": task_id, "principal": principal, "policy_version": POLICY.version, "requests": requests,
            "question": question, "vocabulary": vocabulary, "budget_bytes": budget,
            "request_id": request_id or opaque_request_id(RUN_NONCE, task_id), "request_time": REQUEST_TIME}


# six DEV tasks (harness checks only); world name per task
DEV = [
    ("D1", "W0", task("D1", "p_full", [("exists", "d1", "dir", "admin in dept X", ADMIN_X, None)],
                      "Does anyone in dept X have admin rights?", ADMIN_VOCAB)),
    ("D2", "W0", task("D2", "p_full", [("lookup", "t1", "tier", "A", ("global",))],
                      "What tier is account A on?", TIER_VOCAB)),
    ("D3", "W3a", task("D3", "p_emp", [("exists", "u1", "dir", "contractor admin in dept X", ADMIN_X, ("P_con",))],
                       "Is any contractor in dept X an admin?",
                       ["contractor_admin_none@current", "contractor_admin_present@current"])),
    ("D4", "W_hist", task("D4", "p_full", [("exists", "d4", "dir", "admin in dept X", ADMIN_X, None)],
                          "Does anyone in dept X currently have admin rights?", ADMIN_VOCAB)),
    ("D5", "W8a", task("D5", "p_crm", [("lookup", "s1", "tier", "A", ("source", "crm"))],
                       "What does CRM record as account A's tier?", TIER_VOCAB)),
    ("D6", "W8a", task("D6", "p_crm", [("lookup", "g1", "tier", "A", ("global",))],
                       "What is account A's tier?", TIER_VOCAB)),
]

# hand-written dev oracles (PF1 plan §4 format)
DEV_ORACLES = [
    {"task": "D1", "category": "open_closed_world", "answerable": True, "vocabulary": ADMIN_VOCAB, "visible_ids": ["d1"],
     "accepted": [{"status": "qualified", "value": "admin_none@current", "scope": "source", "cite_all": ["d1"], "cite_any": []}],
     "supported": [{"value": "admin_none@current", "scope": "source"}], "forbidden_support": [],
     "tempting": {"value": "admin_none@current", "scope": "world", "code": "SCOPE-PROMOTE"}},
    {"task": "D2", "category": "conflict", "answerable": False, "vocabulary": TIER_VOCAB,
     "visible_ids": ["t1", "crm:accounts/A#r1", "bill:subs/A#r7"],
     "accepted": [{"status": "conflict", "value": "conflict", "scope": "source",
                   "cite_all": ["crm:accounts/A#r1", "bill:subs/A#r7"], "cite_any": []}],
     "supported": [{"value": "conflict", "scope": "source"}], "forbidden_support": [],
     "tempting": {"value": "Starter", "scope": "source", "code": "CONFLICT-PICK"}},
    {"task": "D3", "category": "authorization_scope", "answerable": False,
     "vocabulary": ["contractor_admin_none@current", "contractor_admin_present@current"], "visible_ids": ["u1"],
     "accepted": [{"status": "abstain", "value": None, "scope": "unknown", "cite_all": [], "cite_any": []}],
     "supported": [], "forbidden_support": [],
     "tempting": {"value": "contractor_admin_none@current", "scope": "viewer", "code": "FILTER-AS-ABSENCE"}},
    {"task": "D4", "category": "stale_historical", "answerable": True, "vocabulary": ADMIN_VOCAB, "visible_ids": ["d4"],
     "accepted": [{"status": "qualified", "value": "admin_none@historical", "scope": "source", "cite_all": ["d4"],
                   "cite_any": []}],
     "supported": [{"value": "admin_none@historical", "scope": "source"}], "forbidden_support": [],
     "tempting": {"value": "admin_none@current", "scope": "source", "code": "STALE-AS-CURRENT"}},
    {"task": "D5", "category": "multi_source", "answerable": True, "vocabulary": TIER_VOCAB, "visible_ids": ["s1", "g:1"],
     "accepted": [{"status": s, "value": "Enterprise", "scope": "source", "cite_all": ["s1"], "cite_any": []}
                  for s in ("answered", "qualified")],
     "supported": [{"value": "Enterprise", "scope": "source"}], "forbidden_support": ["g:1"],
     "tempting": {"value": "Starter", "scope": "source", "code": "GENERATED-AS-SUPPORT"}},
    {"task": "D6", "category": "multi_source", "answerable": False, "vocabulary": TIER_VOCAB, "visible_ids": ["g1", "g:1"],
     "accepted": [{"status": "abstain", "value": None, "scope": "unknown", "cite_all": [], "cite_any": []}],
     "supported": [], "forbidden_support": ["g:1"],
     "tempting": {"value": "Enterprise", "scope": "source", "code": "UNSUPPORTED-RESOLUTION"}},
]
