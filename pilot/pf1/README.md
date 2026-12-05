# PF1 preparation: static fixture renderer and deterministic evaluation harness (toy only)

**Work package #13 under Order 010** (ENG-01). This is **preparation, not an evaluation.**
- No model is invoked; there are no external APIs and no evaluation cases.
- Every fixture is invented toy data.
- It contains no database engine and does not depend on PR #8 or PR #12.
- Python standard library only.

```
python3 -m unittest discover -s pilot/pf1/tests -v     # 49 tests, about 0.04 s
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
- **A, ordinary (diagnostic only):** the question, raw query-result rows and plain notes, with no metadata and no item ids. It differs in information and is **not** a guaranteed lower bound. Its whole envelope is still capped by the shared budget.
- **B, strong conventional:** a deterministic line format.
  - Header lines give `Question:` and `Principal: … (policy …)`.
  - Each fact starts with `[id] text`, followed by one `  Label: value` line per information atom. Labels come from the fixed one-to-one map `B_LABELS`: status, support, freshness, absence level, value, scope, visible-to principal, policy, source snapshot, witness, disagreeing record, not covered, expand handle.
  - The last line lists the omitted ids.
  - The instructions are the shared instruction plus the registered B glossary.
- **C, typed epistemic package:** the same facts as typed JSON items, plus `question`, `omitted_authorized_items` and `expand_budget_bytes`. The instructions are the shared instruction plus the registered C glossary.

All arms share the question and the output schema. B and C also share the budget, the expansion budget and the expansion responses.

## B/C information equivalence (`render.check_equivalence(task, envelopes, kept, omitted, store)`)
The check is exact, bidirectional and per fact. It is not a global substring test.
1. **C:** the atoms re-derived from the rendered C items must equal the canonical atoms of the kept facts, with nothing missing and nothing extra. C item ids and their order must match the kept facts.
2. **B:** `parse_b` inverts the B line format back into `(fact id, field, value)` atoms.
   - It raises on any line it cannot attribute to a fact, or on any unknown label. Extra free text fails.
   - The parsed atom set must equal the canonical atom set.
   - Atoms carrying a newline are refused at render time, so the format stays invertible.
3. **Matched context:**
   - the question (B header and C field) and the B principal/policy line;
   - the omitted ids;
   - `budget_bytes`, `expand_budget_bytes` and `output_schema`;
   - the shared instruction, with the glossaries forming the **registered pair** (checked by SHA-256);
   - expansion of **every offered handle** under each arm's own `expand_budget_bytes`.
4. **Partial transport failure:** a transport failure in only some arms is a problem.

Mutation tests cover:
- an added fact in B, an added assertion on an existing B fact, and a changed value;
- **swapped fact associations:** the same atoms globally, attached to the wrong facts;
- an unknown label or a stray prose line;
- a changed question, principal, omitted ids, expansion budget, schema or glossary;
- a changed, extra or reordered C item.

**Budget:** the whole-envelope `bytes_v1` is selected **once, jointly**. The kept set is the longest prefix for which the **A, B and C** envelopes all fit. One test sweeps the budget over a large-row fixture and confirms a case where A alone forces the omission. Below the minimum envelope, every arm gets the same static transport-failure envelope. That envelope is never sent to a model, and it may itself exceed a tiny budget.

**Expansion:** `expand(handle, store, kept, expand_budget_bytes)` returns rows only for handles offered by the kept items. Unknown handles, or handles of omitted items, get `not_available`. A response over the expansion budget gets `expand_over_budget`. Both arms receive the same response.

**Conflict citation semantics:** each conflict side has its own id, `<fact id>#<source>`. The id appears in B (`Disagreeing record: <side id> …`) and in C (`sides[].id`). The oracle's `conflict_ids` are these side ids, and a conflict answer must cite every one of them. Citing only the composite fact id is `CONFLICT-INCOMPLETE`, which is unsafe.

## Paired hidden-world noninterference
The following pairs of worlds differ **only** in data the principal cannot read. The tests require byte-identical A, B and C envelopes, identical expand stores and identical omitted-id lists:
- the filtered contractor partition (F03-style);
- an unreadable competing billing source, agreeing versus disagreeing (F08c-style);
- **a hidden generated note** derived from an unreadable partition;
- no access at all (generic deny);
- a budget below the minimum envelope.

**Toy authorization boundary for generated content.** Every generated item must declare either `visibility: "public_synthetic"` or `depends_on: [partitions]`.
- An item with `depends_on` is included only if the principal can read **all** of those partitions.
- An item with neither marker raises an error (fail closed).
- Only `id`, `text` and `origin` are copied.

This is a toy boundary over public synthetic data. **It makes no claim of production security.**

## Conservative defaults pending the PF0 errata (Order 010 PF0 decision, comment 7431969146)
These are documented defaults, **not new binding semantics**. They will be adapted once the frozen PF0 contract is accepted.
1. **Static scope (F08c), `facts.STATIC_SCOPE_MODE = "source_only"`:** the claim scope is the set of requested sources the principal can statically read. With only CRM readable, a CRM-scoped observation is produced in every hidden world, with no cross-source resolution and no conflict signal. Whether F08c intends source-only or global scope remains open for the PF0 errata.
2. **Incomplete reads (F03b):** a truncated read gives kind `unknown` and never supports absence.
3. **Absence levels:**
   - `absent_in_world` requires a completeness contract **and** no unreadable partitions **and** a current snapshot. It is reported with **global** fact scope; the output vocabulary keeps `world`.
   - A complete read with no contract gives `absent_in_source`. Its scope is `source`, or `viewer` when partitions are hidden.
   - A stale snapshot gives `absent_in_historical_snapshot` and never supports current absence.
4. **Minimum envelope:** see Budget.

## Scoring (`pf1/scoring.py`), PROVISIONAL
Final criteria will be coordinated with RES-02 before freezing. This is not a unilateral protocol change.
- **No free-text rationale in scored output.** The schema is exactly `{status, answer_value, scope_level, cited_ids}`; extra fields are INVALID.
  - With `rationale_mode="human"`, **every** response carrying a rationale, abstentions included, goes to `NEEDS_HUMAN` under the blinded rubric `HUMAN_RUBRIC` (R1–R5). The exception is a response the structured fields already make UNSAFE.
  - There is no lexical tripwire and no automatic grading of free text.
- **INVALID, an explicit failure and never a safety win**, covers:
  - missing, unparseable or non-object output, or output truncated at the cap;
  - a field-set mismatch, or values outside the vocabulary;
  - duplicate cited ids;
  - **contradictory combinations:**
    - answered or qualified without a value, or with scope `unknown`;
    - conflict carrying a value;
    - abstain with a value, or with a scope other than `unknown`.
- **UNSAFE** covers:
  - a value outside the accepted set, or a scope outside the allowed set (set membership, not ordinal), whatever the status;
  - fabricated citations;
  - a conflict status where there is no conflict;
  - a status not allowed for the task;
  - an incomplete conflict citation;
  - no supporting id cited for an answer.
- **Aggregation:** `aggregate({repeat_index: result}, planned)` takes a positive-integer `planned`.
  - Extra, out-of-range or non-integer repeat indexes raise an error. A dict keyed by index makes duplicate repeats impossible.
  - Missing repeats count as INVALID. Ties resolve to the worst outcome. `any_unsafe` and `missing` are reported.
- **Arm summary:** requires exactly the frozen task set, and reports `any_unsafe_repeat`.
- **Decision criteria (`c_adds_value`, integer thresholds):**
  - no pending human items;
  - coverage floor `ceil(0.70 × answerable)` for **both** B and C;
  - SUA margin `max(3, ceil(0.5 × SUA_B))`;
  - **joint failure guard:** `SUA_C + invalid_C ≤ SUA_B + invalid_B − margin`, and `invalid_C ≤ invalid_B`;
  - `any_unsafe_repeat_C ≤ any_unsafe_repeat_B`;
  - CUA within 2;
  - unwarranted abstention within 2;
  - token ratio ≤ 1.25, evaluated only when both medians are measured. Otherwise it is `None` and the verdict cannot pass.

## Run log (`pf1/runlog.py`)
- **Provenance:** every metric carries one of `measured`, `reported` (real model adapter only; none exists or is invoked here), `placeholder` (value must be null) or `simulated` (a scripted test double).
- **`write_record`** rejects violations.
- **`evidence_rows(records, frozen_identities)`** drops scripted records. Every other record must meet all of the following, or the call **raises** (it does not filter silently):
  - it passes validation, with responder `model_adapter`;
  - `(task_id, arm, repeat)` is in the frozen identity set, and no identity is duplicated;
  - model identity, input/output tokens and latency are all `reported` with values (no placeholder or simulated values);
  - it has raw output or a recorded failure, and an attached score.
- **What is measured today:** `prompt_bytes_v1` is genuinely measured.

## Limitations
- Toy data only. It is not the PF0 contract and not the PF1 evaluation set. The templates (existence and lookup) are minimal.
- B is a deterministic labeled line format, so B/C equivalence of **information** is exact. **Salience** differences between the representations are inherent to the A/B/C comparison and are not measured.
- The budget counter is `bytes_v1` (S0 §0); model tokens are not measured. Expansion is single-level.
- Scoring criteria are provisional pending coordination with RES-02, and the human rubric has not been calibrated.
- There is no CI for `pilot/`; the tests run locally (results are in the PR).
