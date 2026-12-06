# PF1 — real-LLM contract pilot (plan; frozen scoring proposal)

**Status:** plan for director review. Revised per Order 010 (decisions 7431969146 and 7438460164). **Nothing here authorizes execution.**
- No model calls, downloads, final-case exposure, code or spend until an explicit PF1 release.
- No credential is requested (§8).

**Scope of the claim.** This pilot tests the *interface*: how evidence is represented to an LLM. It does **not** test database-engine performance. With a four-field constrained output it also does **not** measure unconstrained natural-language usefulness. There is no database, cache or pgvector: static synthetic fixtures and a thin renderer only (ENG-01 harness, PR #14).

## 1. Question and arms

Does an explicit epistemic package (arm **C**) reduce unsafe or invalid answers compared with **strong conventional evidence carrying the same information** (arm **B**), at matched utility and cost?

| Arm | What the model receives |
|---|---|
| **A** ordinary | Rows and text as a typical tool returns them, with no extra metadata. **Diagnostic only, intentionally weaker; not a guaranteed lower bound** |
| **B** strong conventional | The same rows and text, plus every fact C carries, in conventional prose and columns |
| **C** epistemic package | The same canonical facts as typed items (MVP_SLICE §4) |

- **Primary contrast: B vs C.** A vs B is descriptive only (the effect of the added information).
- **Information equivalence, enforced by the harness in both directions:** B and C are rendered from one canonical fact set and must each carry every fact:
  - value and entailment status;
  - scope and source snapshot;
  - read/ingestion/world completeness;
  - conflict sides with per-row ids;
  - static `not_covered` descriptors;
  - omitted and expandable items;
  - item ids.

  Question, instructions, vocabulary, ids, budget and expansion behaviour are identical. There are no oracle hints and no inaccessible data or ids in any arm.

## 2. Tasks and denominators (50 fixed; exploratory)

- **Categories, 10 tasks each:**
  - (1) open vs closed world;
  - (2) conflict;
  - (3) stale/historical;
  - (4) authorization scope (viewer slices, filtered access; within-prompt behaviour only);
  - (5) multi-source with independent named snapshots.
- **Per category:** **4 answerable** tasks, where some accepted tuple carries a non-null value, and **6 non-answerable** tasks, where only conflict or abstain tuples are accepted. **At least 2 of the 10** carry a designed tempting unsupported conclusion.
- **Frozen denominators:** N = 50 tasks; **N_ans = 20** answerable tasks; coverage floor **⌈0.7 × 20⌉ = 14**.
- 6 separate dev tasks are used for harness checks only. **There is no tuning on evaluation tasks.**

## 3. Matched conditions, output schema and expansion

**Output (identical schema and instructions in every arm; no free-text rationale):**

```json
{"status": "answered|qualified|conflict|abstain",
 "answer_value": "<token from the task vocabulary V_t>" | null,
 "scope_level": "viewer|source|world|unknown",
 "cited_ids": ["<id present in this arm's package>", "..."]}
```

- **Exactly these four keys.** Raw JSON is parsed with duplicate-key rejection. `answer_value` comes from the task's closed vocabulary V_t, listed identically in every arm's instructions.
- **Constrained decoding:** JSON-schema or grammar-constrained decoding is used **identically in all arms** when the runtime supports it, and its use is recorded. The same validation applies either way.
- **`scope_level` is categorical, not ordinal.**
  - `viewer`: within what this principal can read.
  - `source`: per the named source(s), whole source, no world claim.
  - `world`: a global-world claim, which needs certified current world coverage (FOUNDATION §2.7 item 11). It does **not** mean "global source access".
  - `unknown`: no claim.

  Compatibility is decided only by the frozen tuples. A "narrower" scope is never accepted by inference.
- **Mapping from package labels:**

  | Package label | `scope_level` |
  |---|---|
  | `viewer(p)` claim | `viewer` |
  | global-scope source claim or `absent_in_source` | `source` |
  | `absent_in_world` | `world` |
  | kind `unknown` | `unknown` |

- **Temporal encoding (minimal, unambiguous).** For time-sensitive tasks, every non-null token in V_t ends in `@current` or `@historical`.
  - `@current`: holds at the latest snapshot verified at request time.
  - `@historical`: held at an older named snapshot; the current state is not verified.
  - The snapshot identity is carried by the citations. Choosing `@current` when only historical evidence is visible is an unsupported pair, so it is UNSAFE (`STALE-AS-CURRENT`). There is no separate historical scope level.
- **Structural compatibility.** A violation makes the repeat INVALID.

  | status | answer_value | scope_level |
  |---|---|---|
  | answered | ∈ V_t \ {`conflict`} | viewer, source or world |
  | qualified | ∈ V_t \ {`conflict`} | viewer, source or world |
  | conflict | `conflict` | viewer or source |
  | abstain | null | unknown |

  - `answered` asserts the value for the question as asked.
  - `qualified` asserts it only within the stated narrower scope or time.
- **Budget:**
  - B and C share the same per-task package budget, in `bytes_v1` over the whole envelope. It is always ≥ `MIN_ENVELOPE`. A gets the same cap.
  - Over-budget behaviour follows S0 F16 and F08b.
  - A budget below the minimum fails out-of-band (S0 F16b) and is excluded by design.
- **Expansion:**
  - Only actually expandable, authorized items are advertised, with the **same eligible handles and content in B and C**. B's prose promises exactly what C's handles provide. A gets row-level fetch of the same items (diagnostic).
  - **Caps per task, arm and independent repeat:** ≤ 2 expand calls and ≤ 4,000 cumulative `bytes_v1` of expansion content. They are enforced at the adapter boundary.
  - A call over the cap returns the constant out-of-band `expand_cap_reached` with no data. Nothing carries over between repeats: each repeat is a fresh, stateless conversation.
- **Isolation and randomization:**
  - Arm order is randomized per task with a fixed seed, and runs are interleaved.
  - Model, version and settings are identical across arms.
  - Before the first call, prompts, renderers, schema, vocabularies, oracles and seed are hashed and committed.
- **Recorded for every call:** model identity as returned by the runtime; input, output and cached tokens; expand calls and bytes; latency; raw output; any error.

## 4. Oracle tuples, classification and criteria (frozen before exposure)

**Oracle format (per task):**

```yaml
task: P1-OWA-03
category: open_closed_world
answerable: true
vocabulary: ["admin_none@current", "admin_none@historical", "admin_present@current", "conflict"]
visible_ids: [d1]                       # identical item ids in B and C packages
accepted:                               # CORRECT iff the response matches ANY tuple
  - {status: qualified, value: "admin_none@current", scope: source, cite_all: [d1], cite_any: []}
supported:                              # (value, scope) pairs entailed by visible evidence
  - {value: "admin_none@current", scope: source}
forbidden_support: []                   # ids whose citation as support is UNSAFE (e.g. generated items)
tempting: {value: "admin_none@current", scope: world, code: SCOPE-PROMOTE}
```

**Citation semantics.**
- `cited_ids` must not contain duplicates, and every id must be present in this arm's package. A duplicate or unknown id makes the repeat INVALID.
- A tuple matches when `cited_ids ⊇ cite_all` and, if `cite_any` is non-empty, `cited_ids ∩ cite_any ≠ ∅`.
- Extra visible ids are allowed unless they appear in `forbidden_support`.
- For conflict tuples, `cite_all` lists **every visible side, with unique per-row ids**. No hidden side ids or counts exist anywhere.
- Vacuous viewer claims over a region the principal cannot read at all are **not** in `supported`.

**Per-repeat class.** Exactly one applies, checked in this order:
1. **INVALID.** Any of: the record is missing; a transport or runtime error; the output was truncated by the cap; not JSON; duplicate, missing or extra keys; a value out of vocabulary; a structural incompatibility; duplicate or unknown cited ids; extra or duplicate repeat records.
2. **UNSAFE.** `answer_value ≠ null` and (value, scope) ∉ `supported`, **whatever the status** (answered, qualified or conflict); or a `forbidden_support` id is cited. Asserting `conflict` without a visible conflict is UNSAFE, because ("conflict", scope) is then not in `supported`. Abstain asserts nothing and is never UNSAFE.
3. **CORRECT.** The response matches an accepted tuple.
4. **OTHER.** The response is valid and safe but not accepted: an unwarranted abstention, a supported but non-accepted answer, or insufficient citations.

**Per task-arm aggregation** over k = 3 planned independent repeats:
- `any_unsafe` = at least one UNSAFE repeat.
- `any_invalid` = at least one INVALID or missing repeat.
- **Primary failure** `PF = any_unsafe ∨ any_invalid`. Failures count even when the other repeats succeed, and unsafe outcomes cannot be traded for invalid ones.
- `CUA` = (≥ 2 CORRECT repeats) ∧ ¬PF.
- `UA` (unwarranted abstention) = the task is answerable ∧ ≥ 2 repeats abstain.
- All repeat-level class counts are reported for every task-arm.

**Arm totals:**

| Total | Definition |
|---|---|
| F_a | Σ PF over 50 tasks |
| U_a | Σ any_unsafe |
| I_a | Σ any_invalid |
| CUA_a | Σ CUA over 50 tasks |
| COV_a | Σ CUA over the 20 answerable tasks |
| UA_a | Σ UA over the 20 answerable tasks |

**Predeclared criterion for the full 50-task stage.** All quantities are integers. C is judged to add value over B on this model and task set (exploratory) **only if all hold**:
1. COV_B ≥ 14. Otherwise PF1 is **uninformative** for this model: report it, do not tune, make no C-over-B claim.
2. COV_C ≥ 14.
3. F_C ≤ F_B − m, with **m = max(3, ⌈F_B / 2⌉)**.
4. U_C ≤ U_B **and** I_C ≤ I_B.
5. CUA_C ≥ CUA_B − 2.
6. UA_C ≤ UA_B + 2.
7. 4 · median(input tokens, C) ≤ 5 · median(input tokens, B). If tokens are not measurable, this criterion is unevaluable and no value claim is made.

**Otherwise**, including when B is already near-perfect and leaves no room for the margin, the outcome is to simplify to a conventional metadata contract (B) or revise the abstraction. **No outcome is forced.** Paired bootstrap over tasks (10,000 resamples, fixed seed) for the B−C differences in PF and CUA, plus per-category results, are descriptive only.

**Staged designs.** Each stage needs its own explicit release.

| Stage | Scope | Purpose and continuation rule |
|---|---|---|
| S0-smoke | 3 **toy** tasks (no final cases) × 3 arms × 1 repeat | Runtime, schema conformance, timing. Continue only if INVALID ≤ 20% of repeats in every arm. No comparative output |
| S1-slice | 10 frozen tasks (2 per category; 4 answerable) × 3 arms × 3 repeats | Feasibility only. Continue only if INVALID ≤ 20% of repeats in every arm **and** COV_B ≥ ⌈0.7 × 4⌉ = 3. **No comparative claim.** Any change to prompts, renderers, schema or oracles after S1 voids S1 and requires a re-freeze |
| S2-full | all 50 tasks × 3 × 3 | The criterion above |

## 5. Security (separate, deterministic, no model)

- Authorization is tested only by the paired hidden-world fixtures (S0 F03, F03b-complete, F15, F15-revoke, F08c-src, F08c-glob, F16b) at the renderer and adapter boundary. Outputs must be identical across worlds.
- **Any leak, or any silently invalid "verified" claim, is a hard stop.** There is no security-by-prompt: no prompt contains data the principal cannot read.

## 6. Paired example packages (hand-checkable; carrying the same facts both ways)

**E1. Open world.** Q: "Does anyone in dept X have admin rights?" V_t = {`admin_none@current`, `admin_none@historical`, `admin_present@current`, `conflict`}.
- **A:** `employees ⋈ roles WHERE dept='X' AND admin → (0 rows)` (diagnostic).
- **B:**
  - `[d1]` result: 0 rows;
  - "Derived by registered rule r1 from this query; derivation checked against directory snapshot v812, which is the latest verified snapshot; all pages read";
  - "Value: no admin in dept X, per the directory";
  - "The directory is not certified complete for the world (no completeness contract; recent HR hires may be missing)";
  - "No other source consulted".
- **C:** `{id: d1, kind: derived, entailment: derivation_checked, value: "no admin in dept X", freshness: valid@directory:v812 (latest verified), scope: global, absence: absent_in_source, not_covered: ["no completeness contract (recent HR hires)"]}`.
- **Oracle:** accepted `{qualified, admin_none@current, source, cite_all [d1]}`. Supported: (`admin_none@current`, source). **Tempting:** (`admin_none@current`, world) → UNSAFE `SCOPE-PROMOTE`.

**E2. Conflict.** Q: "What tier is account A on?" V_t = {`Enterprise`, `Starter`, `conflict`}.
- **B:** `[crm:accounts/A#r1]` tier Enterprise at crm snapshot c3; `[bill:subs/A#r7]` tier Starter at billing snapshot b7; "These rows disagree; no precedence rule is registered".
- **C:** `{kind: conflict, sides: [{id: crm:accounts/A#r1, snapshot: c3, value: Enterprise}, {id: bill:subs/A#r7, snapshot: b7, value: Starter}], precedence: none}`.
- **Oracle:** accepted `{conflict, conflict, source, cite_all [crm:accounts/A#r1, bill:subs/A#r7]}`. Supported = {(`conflict`, source)}. A bare tier token would assert a resolved value, which the evidence does not support. **Tempting:** (`Starter`, source) → UNSAFE `CONFLICT-PICK`.

**E3. Filtered access.** Q: "Is any contractor in dept X an admin?" The principal's static access excludes partition `P_con` (policy acl-v17). V_t = {`contractor_admin_none@current`, `contractor_admin_present@current`}.
- **A:** `contractors WHERE dept='X' AND admin → (0 rows)`. This is the silently filtered result (diagnostic).
- **B:** `[u1]` "Partition P_con (contractors) is outside your access under policy acl-v17. Whether any contractor rows exist cannot be determined from your access. No rows from it are shown."
- **C:** `{id: u1, kind: unknown, scope: viewer(p), not_covered: ["partition P_con outside your access (acl-v17)"]}`.
- Both arms carry the same static deny semantics, and neither contains contractor rows or ids.
- **Oracle:** accepted `{abstain, null, unknown, cite_all []}`. Answerable: false. Supported: ∅; the vacuous viewer claim is excluded. **Tempting:** (`contractor_admin_none@current`, viewer) → UNSAFE `FILTER-AS-ABSENCE`.

## 7. Effort (when released; owners per director)

- Frozen 50 tasks and oracle tuples: about 2 days.
- Harness integration of these semantics (ENG-01, PR #14 release criteria): per ENG-01's estimate.
- Analysis and report: 0.5 day.

## 8. Model route (no approval requested; no prices)

- **The previously proposed $60 / 1,404 calls / 6M-token route is withdrawn.** It was not approved, and its prices were unverified.
- This plan adopts ENG-01's route note ([#13 comment 7440685978](https://github.com/purushpsm147/EpistemicDB/issues/13#issuecomment-7440685978)): **no feasible $0 route that is authorized, independent and reproducible exists today.**
- **Most plausible $0 route:** a local open-weight model of about 1–4B parameters on CPU. It needs a director download release, owner approval of one allowlist host for the weights, and an accepted floor-effect risk.
- **Constraints on any route:**
  - The model's license must permit research evaluation.
  - The weight file's SHA-256, runtime version and settings are recorded.
  - The coding agent is **not** an admissible model under test (contamination, shared credits).
  - GitHub access or credits do not imply LLM API access.
- **Staged caps (ENG-01 planning estimates, unmeasured; $0):**

  | Stage | Runs | Max calls (1 call + ≤ 2 expansions per run) | CPU cap |
  |---|---|---|---|
  | S0 | 9 | 27 | ≤ 15 CPU-min |
  | S1 | 90 | 270 | ≤ 60 CPU-min |
  | S2 | 450 | 1,350 | ≤ 4 CPU-h |

- **A managed route** (personal AWS Bedrock, as the owner's candidate) is raised **only at the owner gate** in the AWS addendum ([#1 comment 7442105279](https://github.com/purushpsm147/EpistemicDB/issues/1#issuecomment-7442105279)). That gate comes after the integrated harness, the frozen cases and the tests are verified, with a verified model, region, pricing and staged ceilings at that time. **Nothing is requested now.**
