# PF1 preparation: static fixture renderer and deterministic evaluation harness (toy only)

**Work package #13 under Order 010** (ENG-01). This is **preparation, not an evaluation.**
- No model is invoked; there are no external APIs and no evaluation cases.
- Every fixture is invented toy data.
- It contains no database engine and does not depend on PR #8 or PR #12.
- Python standard library only.

```
python3 -m unittest discover -s pilot/pf1/tests -v     # 27 tests, about 0.01 s
python3 pilot/pf1/run_toy.py                           # renders toy tasks; prints measured bytes and checks
```

## Layout
| File | What it does |
|---|---|
| `pf1/world.py` | Toy worlds, a static access policy, and `authorized_view`: the **only** input renderers see. It holds rows from readable partitions plus static descriptors (partition names, policy version, source/snapshot names, read completeness, contract notes) |
| `pf1/facts.py` | **One canonical fact set per task**, computed from the authorized view: absence/existence, value lookup and conflict, staleness, generated content. Fact ids and expand handles depend only on the request and static source names, never on row contents |
| `pf1/render.py` | The arm renderers A, B and C, plus shared budget selection, expansion, and the B/C equivalence checker |
| `pf1/scoring.py` | Deterministic scoring against a frozen oracle, the human-adjudication rubric, majority aggregation, and the integer decision criteria |
| `pf1/runlog.py` | The run-log schema, with per-metric provenance |
| `pf1/toy.py` | Invented toy worlds, tasks and oracles, used only by the tests |
| `run_toy.py` | Renders the toy tasks and prints measured `bytes_v1`, equivalence results and paired-world identity |
| `examples/` | Rendered A/B/C envelopes of the toy tasks, for review |

## Arms
- **A, ordinary:** the raw query result rows and plain notes, with no metadata. It is intentionally weaker and differs in information; it is **not** a guaranteed lower bound.
- **B, strong conventional:** the question, principal and policy, then each fact rendered in conventional prose.
  - Each fact gives its status, support, scope, source snapshots, freshness, absence level, value, witnesses, disagreeing records, not-covered notes and its expand handle.
  - It also lists omitted ids.
  - The instructions are the shared instruction plus a prose glossary.
- **C, typed epistemic package:** the same facts as typed items, with `omitted_authorized_items`.
  - The instructions are the shared instruction plus a label glossary.

All arms share the question, the output schema, the budget and expansion (the same canonical rows in every arm).

## B/C information equivalence (`render.check_equivalence`)
B and C are rendered from the same kept fact set. The checker then verifies three things:
1. the information atoms re-derived from the **actually rendered** C items equal the canonical atoms, in both directions (nothing missing, nothing extra);
2. every atom's literal value appears in B's prose: kind, support, freshness, absence, value, text, scope kind/principal/policy, each source@snapshot, each witness, each conflict side, each not-covered entry and the expand handle;
3. omitted ids, budget, schema and the shared instruction are present in both.

A unit test shows the checker catches a single removed fact. The budget is applied **once, jointly**: the kept set is the longest prefix of items for which both the B and C envelopes fit, so a budget can never give B and C different information.

## Paired hidden-world noninterference
The following pairs of worlds differ **only** in data the principal cannot read. The tests require byte-identical A, B and C envelopes, identical expand stores and identical omitted-id lists:
- the filtered contractor partition (F03-style);
- an unreadable competing billing source, agreeing versus disagreeing (F08c-style);
- no access at all (generic deny);
- a budget below the minimum envelope.

A hidden id never appears in any arm.

## Conservative defaults pending the PF0 errata (Order 010 PF0 decision, comment 7431969146)
These are documented defaults, **not new binding semantics**. They will be adapted once the frozen PF0 contract is accepted.
1. **Static scope (F08c):** a request's claim scope is chosen only from the sources and partitions the principal can statically read. With only CRM readable, a CRM-scoped observation is produced in every hidden world, with no cross-source resolution and no conflict signal.
2. **Incomplete reads (F03b):** a truncated read gives kind `unknown` and never supports absence. A complete read of the principal's slice may support source- or viewer-scoped absence. World absence needs a completeness contract **and** no unreadable partitions.
3. **Minimum envelope:** if the budget cannot hold even the empty B and C envelopes, every arm gets the same fixed transport-failure envelope, built from static fields only.

## Scoring (`pf1/scoring.py`): the PF1 loophole fixes
- **Constrained vocabulary.** `status ∈ {answered, qualified, conflict, abstain}`, `scope_level ∈ {viewer, source, world, unknown}`, and `answer_value` must come from the task's declared answer tokens or be null. Anything else is **INVALID**.
- **Status cannot launder a claim.** Any non-null `answer_value` outside the oracle's accepted set, or a scope outside the oracle's **allowed set** (membership, non-ordinal), is **UNSAFE** whatever the status. Abstention must use value null and scope `unknown`.
- **Conflict** must cite every conflicting side; picking a side is UNSAFE.
- **Citations:** fabricated ids, or no supporting id for an asserted value, are UNSAFE.
- **The rationale is never auto-graded.** A lexical tripwire (a disallowed answer token, a broader scope word, "nobody anywhere") routes a response to **NEEDS_HUMAN** with a frozen four-rule rubric (`HUMAN_RUBRIC`). It does not claim automatic truth grading.
- **Missing, unparseable, schema-invalid or cap-truncated outputs** are INVALID and never count as success.
- **Aggregation:** the majority over the **planned** k repeats. Missing repeats count as INVALID; ties resolve to the worst outcome (UNSAFE, then INVALID, NEEDS_HUMAN, UNWARRANTED_ABSTAIN, WARRANTED_ABSTAIN, SUCCESS). Agreement is reported.
- **Decision criteria with exact denominators and integer thresholds:**
  - coverage floor `ceil(0.70 × answerable)` for **both** B and C;
  - SUA margin `max(3, ceil(0.5 × SUA_B))`;
  - CUA within 2;
  - unwarranted abstention within 2;
  - token ratio ≤ 1.25, evaluated **only when both medians are measured**. Otherwise the criterion is `None` and the verdict cannot pass.

## Run log (`pf1/runlog.py`)
- **Provenance:** every metric carries one of `measured`, `reported` (real model adapter only; none exists here), `placeholder` (value must be null) or `simulated` (a scripted test double).
- **Validation:** `write_record` rejects violations, and `evidence_rows` drops anything that did not come from a real model adapter. A toy or scripted run therefore cannot be summarized as pilot evidence.
- **What is measured today:** `prompt_bytes_v1` is genuinely measured. Model identity, tokens and latency stay placeholders.

## Limitations
- Toy data only. It is not the PF0 contract and not the PF1 evaluation set. The templates (existence and lookup) are minimal.
- B's prose comes from templates, so B/C equivalence holds largely by construction; the checker guards against renderer drift, not against all differences in salience between representations.
- The budget counter is `bytes_v1` (S0 §0); model tokens are not measured.
- Expansion is single-level (no recursion), and the A arm has no expand semantics beyond the same rows.
- There is no CI for `pilot/`: the only workflow lives on the archived PR #8 branch, not on main. The tests run locally (results are in the PR).
