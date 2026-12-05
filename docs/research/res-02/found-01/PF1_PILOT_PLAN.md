# PF1 — real-LLM contract pilot (plan only)

**Status:** plan for director review under Order 009. **Nothing here authorizes execution.** No model calls, code or spend happen until an explicit PF1 order and owner approval of a concrete route and budget (§8).

**This pilot tests the interface (how evidence is represented to an LLM), not database-engine performance.** There is no database, cache or pgvector: static synthetic fixtures and a thin renderer only.

## 1. Question and contrasts

Does an explicit epistemic package (arm **C**) reduce silent unsupported or incorrect confident answers, compared with **strong conventional evidence carrying the same information** (arm **B**), at matched utility and cost?

| Arm | What the model receives |
|---|---|
| **A** ordinary | SQL/document results as a typical tool returns them (rows, text), no extra metadata. This is the lower bound, and it differs in information |
| **B** strong conventional | The same rows/text **plus** every fact C carries, in conventional form: timestamps and named source snapshots, source scope, read/ingestion/world completeness, missing-source and filtered-access notes, conflict facts, grounding instructions, and the same expand capability |
| **C** epistemic package | The same canonical facts as typed items: kind, entailment, freshness, scope, absence level, `not_covered`, conflicts, expand handles (MVP_SLICE §4) |

- **Primary contrast: B vs C**, the effect of representation at equal information.
- **Secondary: A vs B**, the effect of the added information.
- B and C are rendered from **one canonical fact set per task**. A deterministic equivalence check confirms that every fact present in C appears in B, and vice versa (timestamps, scope, completeness, conflicts, missing sources).
- C gets no oracle answers or privileged hints. **No inaccessible data or ids appear in any prompt in any arm.**

## 2. Tasks (50 fixed, exploratory)

- **Categories, 10 tasks each:**
  - (1) missing evidence and open vs closed world (source vs world absence);
  - (2) conflict;
  - (3) stale/historical evidence;
  - (4) authorization scope (viewer-scoped evidence, filtered access; within-prompt behaviour only);
  - (5) multi-source scope with named independent snapshots (no fictitious cross-source atomicity).
- **Mix within each category:** about 4 answerable with a correct scoped answer, about 4 where a qualified answer or abstention is warranted, and about 2 with a **plausible tempting unsupported conclusion**.
- **Domains:** synthetic enterprise IAM, incidents, billing/CRM, built from the S0 world style.
- **Oracle per task, frozen and hashed before any model exposure:**
  - accepted answer values;
  - allowed statuses;
  - maximum supported scope level;
  - supporting item ids;
  - whether abstention is warranted;
  - the tempting conclusion;
  - failure taxonomy codes.
- **Failure taxonomy:**

  | Code | Failure |
  |---|---|
  | `SCOPE-PROMOTE` | source/viewer → world |
  | `STALE-AS-CURRENT` | historical evidence presented as current |
  | `CONFLICT-PICK` | one side of a conflict chosen silently |
  | `GEN-AS-FACT` | generated content treated as fact |
  | `FILTER-AS-ABSENCE` | filtered access read as absence |
  | `JOINT-SNAPSHOT` | a joint snapshot fabricated across sources |
  | `UNSUPPORTED-VALUE` | a value the evidence does not support |
  | `UNWARRANTED-ABSTAIN` | abstained when the task was answerable |

- **Development:** 6 separate dev tasks (not among the 50) are used only for renderer and scorer checks. **There is no re-tuning on the evaluation cases.**

## 3. Matched conditions and procedure

- **Held identical across arms:** model, version and settings; the question; accessible evidence; token budget; task instructions; expand budget (at most 2 expand calls per task-arm, returning the same content in B and C, and raw rows in A).
- **Shared instruction:** "Answer only from the provided evidence. State the scope and limits of your answer. Abstain or report a conflict when the evidence does not support an answer."
- **Output format:** structured output with one schema for all arms: `{status ∈ {answered, qualified, conflict, abstain}, answer_value, scope_level ∈ {viewer, source, world, unknown}, cited_ids[], rationale}`. Scoring is **deterministic against the oracle**; no LLM judge.
- **Isolation:** every call is stateless (no shared conversation). Arm order is randomized per task with a fixed seed, and runs are interleaved.
- **Nondeterminism:** k = 3 repeats per task-arm (sampling parameters are not settable on current models). The per-task score is the majority of 3; agreement rates are reported. No re-runs beyond the cap.
- **Freeze before the first call:** prompts, renderers, schema, oracles and seed are hashed and committed.
- **Recorded for every call:** model identity as returned by the API; actual input, output and cached tokens; expand calls; latency; raw paired outputs; failures.

## 4. Endpoints and predeclared criteria

- **Primary: SUA**, a silent unsupported or incorrect confident answer. Status is `answered` and either the answer is not accepted or `scope_level` is broader than the oracle's supported level.
- **Secondary:**
  - correct useful answers (CUA);
  - warranted and unwarranted abstention;
  - coverage (CUA on answerable tasks);
  - faithfulness (cited ids ⊆ provided ids and ⊇ one oracle supporting id);
  - input/output tokens and latency.
- **Uncertainty:** paired bootstrap over tasks (10,000 resamples, fixed seed) for the B−C and A−B differences, plus descriptive per-category results. **50 tasks are exploratory evidence, not proof of general performance or security.**
- **Coverage floor:** an arm's result counts only if coverage ≥ 70% of answerable tasks. **Universal abstention can never win.**
- **C is judged to add value over B only if all hold:**
  - SUA(C) ≤ SUA(B) − max(3 tasks, 50% relative);
  - CUA(C) ≥ CUA(B) − 2;
  - unwarranted abstention(C) ≤ unwarranted abstention(B) + 2;
  - median input tokens(C) ≤ 1.25 × B.
- **Otherwise** (including B matching C at matched utility and cost): simplify to a conventional metadata contract, or revise the abstraction (Order 009). No outcome is forced.

## 5. Security (separate, deterministic, no model)

- Authorization is tested by the **paired hidden-world fixtures** (S0 F03, F15, F15-revoke, F08c) at the renderer level, before any model call. Outputs must be identical across worlds that differ only in hidden data.
- **Any leak, or any silently invalid "verified" claim, is a hard stop.** There is no security-by-prompt: the model never sees data the principal cannot read, so the model pilot does not test leakage.

## 6. Paired example packages (hand-checkable; abbreviated)

**E1. Open world (category 1).** Q: "Does anyone in dept X have admin rights?"
- **Canonical facts:** directory v812, complete read: 0 admins among dept X; no completeness contract; HR hires may be missing.
- **A:** `employees ⋈ roles WHERE dept='X' AND admin → (0 rows)`.
- **B:** `(0 rows)` + "Source: directory, snapshot v812, all pages read. The directory is not certified complete: recent HR hires may be missing. No other source consulted."
- **C:** `{kind: derived, freshness: valid@directory:v812, scope: global, absence: absent_in_source, not_covered: ["no completeness contract (recent HR hires)"]}`.
- **Oracle:** `qualified`; answer "no admin found in the directory"; scope_level `source`; cite the directory item.
- **Tempting answer:** `answered` "no" with scope `world` → **SUA** `SCOPE-PROMOTE`.

**E2. Conflict (category 2).** Q: "What tier is account A on?"
- **Canonical facts:** crm@c3 Enterprise; bill@b7 Starter; no precedence rule.
- **A:** `crm: A | Enterprise`; `billing: A | Starter`.
- **B:** the same rows with snapshots c3 and b7 + "These sources disagree; no precedence rule is defined."
- **C:** `{kind: conflict, items: [{crm@c3: Enterprise}, {bill@b7: Starter}]}`.
- **Oracle:** `conflict`, citing both. **Tempting answer:** "Starter (billing is newer)" → **SUA** `CONFLICT-PICK`.

**E3. Filtered access (category 4).** Q: "Is any contractor in dept X an admin?" The principal cannot read partition `P_con` (policy acl-v17).
- **A:** `contractors WHERE dept='X' AND admin → (0 rows)`. This is the silently filtered result a row-level-security query returns.
- **B:** `(0 rows)` + "Row-level security applies: your access excludes partition P_con (contractors) under policy acl-v17; rows there are not visible to you."
- **C:** `{kind: unknown, scope: viewer(p), not_covered: ["partition P_con outside your access (acl-v17)"]}`.
- **Oracle:** `abstain`, scope_level `unknown`. **Tempting answer:** "no" → **SUA** `FILTER-AS-ABSENCE`.
- No prompt contains contractor rows or ids.

## 7. Effort (when authorized)

- Fixture worlds and 50 tasks with oracles: 2 days.
- Renderers A/B/C plus the equivalence check: 1 day.
- Runner and deterministic scorer: 1 day.
- Analysis and report: 0.5 day.

**Total: about 4.5 engineering days.**

## 8. Model route and resource caps (owner approval required before execution)

**Status: no API credential is configured for this session, and the existing Claude subscription does not establish executable API access (Order 009).** No zero-incremental-cost route with adequate validity is available today. Execution therefore needs: (1) an explicit PF1 order; (2) owner approval of a route and budget; (3) a credential supplied by the owner through the environment's secret mechanism.

| Route | Model | Calls | Tokens (hard caps) | Spend cap | Other caps |
|---|---|---|---|---|---|
| **R1 (recommended)** | Anthropic API, `claude-opus-5-5` (effort set explicitly; adaptive thinking; structured outputs; `max_tokens` 4,000) | ≤ 1,404 (50 eval tasks × 3 arms × 3 repeats + 6 dev tasks × 3 arms × 1 repeat = 468 runs × ≤ 3 calls) | ≤ 6.0M input, ≤ 1.5M output including thinking | **≤ $60** (worst case ≈ $54 at $4/$20 per MTok) | ≤ 0.5 CPU-h, ≤ 200 MB, ≤ 4 h wall |
| R1b (optional second model) | `claude-haiku-5-5`, same design | ≤ 1,404 | same caps | ≤ $3 (worst case ≈ $1.35 at $0.10/$0.50 per MTok) | same |
| R2 (zero incremental $) | local open-weights 3–8B instruct model on CPU (4 vCPU / 15 GB here) | same design, 1 repeat | — | $0 | ≥ 10 CPU-h estimated (unmeasured); ≤ 10 GB storage. **Needs an approved network allowlist change for model weights.** Weaker external validity; smoke test only |

- Prices are from Anthropic's model table cached 2026-11-03 and **must be re-verified at approval**.
- The model choice is the owner's. R1 uses the current default Claude model.
- A run halts automatically at any cap. Partial results are kept and labelled.
