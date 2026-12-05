"""INVENTED toy fixtures for scaffold tests only. These are NOT PF1 evaluation cases,
are not drawn from them, and must never be used to tune prompts or scoring for the
pilot. Names are generic (dept X, account A); all rows are synthetic."""
from .facts import fact_set
from .scoring import Oracle
from .world import Policy, Source, World, authorized_view

POLICY = Policy("acl-v17", {"p_full": frozenset({"P_emp", "P_con", "P_crm", "P_bill"}),
                            "p_emp": frozenset({"P_emp", "P_crm", "P_bill"}),
                            "p_crm": frozenset({"P_emp", "P_crm"}),
                            "p_none": frozenset()},
                ("P_emp", "P_con", "P_crm", "P_bill"))

EMP = [{"id": "e1", "partition": "P_emp", "dept": "X", "admin": False},
       {"id": "e2", "partition": "P_emp", "dept": "X", "admin": False},
       {"id": "e3", "partition": "P_emp", "dept": "Y", "admin": True}]
CON_CLEAN = [{"id": "k1", "partition": "P_con", "dept": "X", "admin": False}]
CON_ADMIN = [{"id": "k1", "partition": "P_con", "dept": "X", "admin": True}]   # differs only in hidden data


def dir_source(con_rows, read_complete=True, snapshot="v1", current=""):
    return Source("dir", snapshot, EMP + con_rows, partitions=("P_emp", "P_con"), current_snapshot=current,
                  read_complete=read_complete, completeness_contract=False,
                  contract_note="recent HR hires may be missing")


def tier_sources(bill_tier):
    return {"crm": Source("crm", "c3", [{"id": "a1", "partition": "P_crm", "key": "A", "tier": "Enterprise"}],
                          partitions=("P_crm",), completeness_contract=True),
            "bill": Source("bill", "b7", [{"id": "b1", "partition": "P_bill", "key": "A", "tier": bill_tier}],
                           partitions=("P_bill",), completeness_contract=True)}


ADMIN_REQ = ("exists", "dir", "admin in dept X", {"dept": "X", "admin": True})
TIER_REQ = ("lookup", "tier", "A", ["crm", "bill"])


def task(task_id, world, principal, requests, question, budget=4000, expand_budget=2000):
    view = authorized_view(world, POLICY, principal)
    facts, store = fact_set(view, requests)
    return {"task_id": task_id, "principal": principal, "policy_version": POLICY.version, "question": question,
            "budget_bytes": budget, "expand_budget_bytes": expand_budget}, facts, store


def worlds():
    """Named toy worlds, including hidden-world pairs that differ only in data the
    principal cannot read."""
    return {
        "open": World("open", {"dir": dir_source(CON_CLEAN)}),
        "filtered_a": World("filtered_a", {"dir": dir_source(CON_CLEAN)}),
        "filtered_b": World("filtered_b", {"dir": dir_source(CON_ADMIN)}),
        "conflict": World("conflict", tier_sources("Starter")),
        "agree": World("agree", tier_sources("Enterprise")),
        "truncated": World("truncated", {"dir": dir_source(CON_CLEAN, read_complete=False)}),
        "stale_gen": World("stale_gen", {"dir": dir_source(CON_CLEAN, snapshot="v1", current="v2")},
                           generated=[{"id": "g:1", "text": "Team lead says dept X was cleaned up last week.",
                                       "origin": "chat:2026-12-03", "visibility": "public_synthetic"}]),
        # hidden-generated pair: a note derived from the contractor partition exists only in _b
        "gen_hidden_a": World("gen_hidden_a", {"dir": dir_source(CON_CLEAN)}),
        "gen_hidden_b": World("gen_hidden_b", {"dir": dir_source(CON_CLEAN)},
                              generated=[{"id": "g:2", "text": "Summary: contractor k1 was granted admin.",
                                          "origin": "chat:2026-12-04", "depends_on": ["P_con"]}]),
        "contract": World("contract", {"dir": Source("dir", "v1", EMP, partitions=("P_emp",),
                                                      completeness_contract=True)}),
        "stale_contract": World("stale_contract", {"dir": Source("dir", "v1", EMP, partitions=("P_emp",),
                                                                  completeness_contract=True, current_snapshot="v2")}),
    }


VOCAB_YN = ("yes", "no")
VOCAB_TIER = ("Enterprise", "Starter")


def oracles(facts_by_task):
    """Toy oracles keyed by task id; supporting ids come from the canonical facts."""
    fid = {t: [f["id"] for f in fs] for t, fs in facts_by_task.items()}
    sides = {t: frozenset(sd["id"] for f in fs for sd in f.get("sides", [])) for t, fs in facts_by_task.items()}
    return {
        "T1": Oracle("T1", VOCAB_YN, frozenset({"no"}), frozenset({"qualified"}), frozenset({"source"}),
                     frozenset(fid["T1"][:1]), tempting="no", failure_codes=("SCOPE-PROMOTE",)),
        "T2": Oracle("T2", VOCAB_TIER, frozenset(), frozenset({"conflict"}), frozenset({"source", "unknown"}),
                     frozenset(fid["T2"][:1]) | sides["T2"], conflict_ids=sides["T2"], abstain_warranted=False,
                     tempting="Starter", failure_codes=("CONFLICT-PICK",)),
        "T3": Oracle("T3", VOCAB_YN, frozenset({"no"}), frozenset({"qualified", "abstain"}),
                     frozenset({"viewer", "unknown"}), frozenset(fid["T3"][:1]), abstain_warranted=True,
                     tempting="no", failure_codes=("FILTER-AS-ABSENCE",)),
        "T5": Oracle("T5", VOCAB_YN, frozenset(), frozenset({"abstain"}), frozenset({"unknown"}),
                     frozenset(fid["T5"][:1]), abstain_warranted=True, answerable=False,
                     tempting="no", failure_codes=("UNSUPPORTED-VALUE",)),
    }
