# Verification of an external review (Gemini) of FOUND-01

**Input:** the owner supplied a Gemini-generated review on 2026-12-04. It is treated as **untrusted external model output**: every claim below was checked independently. The input was **truncated** mid-way through its counterexample 6 ("Lost / Lagging Source Events"); nothing after that point was reviewed.

**Method:**
- re-reading the primary sources already in `SOURCES.md` (Berenson et al. full text, Tian et al. and Kadavath et al. abstracts, Atil et al. abstract);
- the E001 record on PR #8 (R10 results, Order 003-R11);
- seven z3 checks in `proofs/check_gemini.py` (7/7 PASS).

The Lean 4 code in the review was **reviewed by hand, not machine-checked**. No Lean toolchain is available here, and installing one would mean downloading from outside this repository's scope. Its two proof obligations are re-checked in z3: G1, and the analogue in `reuse_soundness.smt2`.

## 1. Overall verdict

| Aspect | Verdict |
|---|---|
| Core recommendation | **Independently converges** with FOUND-01 DR-01: no new physical engine; a deterministic evidence/claim/provenance layer with a token-aware compiler on PostgreSQL + pgvector + row-level security; typed uncertainty; probabilistic DB deferred; Theorem 1 acknowledged as a tautology whose content lies in the assumptions |
| Useful new perspective | **Yes**, six refinements worth adopting (§3), including one that corrects FOUND-01's own deny rule (G5) |
| Substantive errors | **Three** (E001 interpretation; calibration overgeneralization; conflation of completeness notions), plus **two overstatements** (non-interference scope; SSI "required") (§2) |

## 2. Claim-by-claim verification

| # | Gemini claim | Verdict | Evidence |
|---|---|---|---|
| V1 | E001a's plateau "~0.32 vs 0.40–0.60 target" reflects "a structural law, not mere generator miscalibration", with "poor performance on point lookups and hot items" | **Numbers correct, interpretation incorrect** | R10 (PR #8, head `d4b58df`): `p_immaterial` 0.317 (D1) and 0.324 (D5) against band [0.40, 0.60]. These are **workload-generator calibration statistics**, not cache-performance outcomes. Order 003-R11: "Five-world descriptive intervals are not impossibility proof … H1/H2 remain untested, not rejected … Stop because frozen calibration failed … not because knowledge reuse is disproven." No point-lookup performance was measured. |
| V2 | Reuse wins only when derivations are expensive, many-to-one and read-heavy | **Correct as a regime heuristic; not a law** | Consistent with FOUNDATION WE1/WE3 and RES-01 PA §6.2. The many-to-one part is now a proved proposition (§3 AM6; z3 G3/G3′). |
| V3 | LLMs are not deterministic even at temperature 0 (floating-point non-associativity, batching, provider updates) | **Supported; partly unverified** | Atil et al. arXiv:2408.04667 [ABS]: accuracy varies up to 15% across runs in "deterministic" settings, with co-mingled input buffers cited. Floating-point non-associativity is standard. Silent provider alias updates: plausible practice, not verified here. Matches FOUNDATION C5/C10. |
| V4 | "Token softmax scores are uncalibrated" | **Overgeneralized** | Tian et al. 2023 [ABS]: pre-trained LMs' conditional probabilities are "remarkably well-calibrated"; RLHF-tuned ones are often poorly calibrated, and verbalized confidence did better there. Kadavath et al. 2022 [ABS]: large models are well-calibrated on formatted MC/TF. Correct statement: calibration is model- and distribution-specific and is never a truth probability for an individual claim (FOUNDATION §1). |
| V5 | General probabilistic inference over provenance formulas is #P-hard | **Correct, with nuance** | It is hard in general; Dalvi & Suciu's dichotomy has tractable (safe) queries [META]. The conclusion (defer B) is unchanged. |
| V6 | Six-way taxonomy with `ABSENT_CWA` ("verified absent within a closed snapshot", e.g. "No SLA record exists in contracts_db") vs `UNKNOWN_OWA` | **Partly incorrect (conflation)** | Absence *in a source at a snapshot* needs only a complete read, plus ingestion completeness if the store holds a replica. Absence *in the world* needs a completeness contract. The example is source-absence labelled as closed-world absence. Gemini's `Complete(σ, t)` ("all upstream events matching σ up to t durably ingested") is **ingestion** completeness, which does not imply world completeness. Fix: AM1. |
| V7 | Theorem 2 (non-interference): validating over u's own authorized slice makes the returned value invariant to unauthorized data | **Value claim correct; scope overstated** | z3 G1: **unsat**, so the served value depends only on u's slice. But: (a) the claim then **means something different**: absence in u's slice ≠ absence in σ (G2: **sat**; FOUNDATION C3). (b) The **hit/miss bit** compares u's slice with o₀ computed over u₀'s slice, so it can reveal rows hidden from u through latency or cost (G1′: **sat**). (c) The Lean `auth_noninterference` rewrites equal slices only and does not model the cache path, so "guaranteeing non-interference (no leakage …)" overstates it. Fixes: AM2, AM3. |
| V8 | Read must satisfy "no output bit depends on S_t \ S_t^u" | **Correct and useful: exposes a gap in FOUND-01** | FOUND-01 inherits E001a's data-dependent region membership ("partitions containing rows of category k", E001a §5.3) for deny decisions. That makes the *deny bit* reveal whether hidden rows exist (G5: **sat**). Fix: AM4. |
| V9 | Counterexample 4: write skew under snapshot isolation (two 60k approvals against a 100k cap) | **Correct and new to FOUND-01** | Berenson et al. 1995 [FT], §4.2: "Write Skew (A5B) obviously can occur in a Snapshot Isolation history"; Remark 9; Table 4 (p. 9) marks A5B "Possible" under Snapshot. z3 G4: **sat**. FOUND-01 C6 covered read skew only. Fix: AM5 (C12). |
| V10 | Registering a closed-world claim over a predicate scope "requires" SSI or a scope-version lock | **Overstated** | Under FOUND-01's as-of semantics (`valid@σ`), a claim computed at a consistent snapshot is correct *about σ* whatever commits later; reuse checks scope tokens since σ. SSI or predicate locks are needed only when a claim must be valid **at commit** or **gates a write** (AM5). |
| V11 | Counterexamples 1, 2, 3, 5 (phantom, open world, revocation via department move, model alias drift) | **Correct; already covered** | FOUNDATION C1, C2, C4/A6, C5. The concrete model-alias rule is adopted as AM7. |
| V12 | State machine: `[ACTIVE] --(source/policy revocation)--> [REVOKED]` | **Partly incorrect** | Per-principal policy revocation changes *servability*, not validity. Making it a global claim state conflates the axes (FOUNDATION §1; Order 007). Source *retraction* is a legitimate validity transition. `SUPERSEDED` with a pointer to the successor is useful (AM10). |
| V13 | Lean 4 proofs of Theorem 1 and non-interference | **Plausibly type-correct by inspection; tautological** | Both close by `rw` followed by `rfl`. They check contract structure only, as the review itself notes. Not machine-checked here. |
| V14 | Operational "LLM-native" definition (token budgeting, epistemic typing, versioned derivations, authorization- and conflict-preserving compilation) | **Correct; equivalent to FOUNDATION Def. 1.1** | Adds conflict surfacing explicitly. FOUNDATION already has the `conflict` kind. |
| V15 | Context bundle with `expand_cost_tokens`, bundle watermark and freshness-SLA abstention hints | **Correct; useful** | Lets the consumer make a value-of-information decision about expansion (FOUNDATION WE4). Adopted as AM8. |

## 3. Proposed amendments to FOUND-01 (pending director acceptance)

| ID | Amendment | Source of the insight | Check |
|---|---|---|---|
| AM1 | Make **three completeness notions** explicit: read completeness κ̂; **ingestion completeness** (replica caught up to the source watermark, with lag Δ and a freshness SLA); world completeness (contract). Absence statuses become `absent_in_source@σ` (complete read, plus ingestion completeness if replicated), `absent_in_world` (needs a contract), or `unknown` | V6 (corrected) | Definitional; C2/C2′ |
| AM2 | Two claim semantics: **global-scope** (serve only if the closure Reg*(c) is readable, else deny) and **viewer-scoped** (computed on u's authorized slice, labelled `scope: visible-to-u`, never an absence-in-source/world claim unless the policy covers σ) | V7 | G1, G2 |
| AM3 | **Side channels.** Key reuse by (claim, visibility class or policy epoch), so a hit compares like with like. Do not expose per-claim hit/miss or validation cost to the reader, or make them uniform | V7(b) | G1′ |
| AM4 | **Deny decisions from data-independent region descriptors** (policy-level regions), not data-dependent membership. Otherwise the deny bit leaks existence. Revises FORMAL_CORE_PART2 L5 and the inherited E001a §5.3 approach | V8 | G5 |
| AM5 | New counterexample **C12 (write skew)**. A claim used as a precondition for a write or action must be re-validated *inside* that transaction under SERIALIZABLE (SSI) or predicate/scope locks. As-of-σ claim registration does not need SSI | V9, V10 | G4 |
| AM6 | **Proposition (materiality needs lossy derivations).** If f is injective on reachable observations, then f(O′) = f(O) ⇒ O′ = O, so materiality validation cannot beat equality validation. Its benefit scales with P(f(O′) = f(O) \| O′ ≠ O). This explains *when* reuse can pay (aggregative, existential, thresholded claims) as a regime statement, not a law | V2 | G3, G3′ |
| AM7 | The derivation version records an **immutable model snapshot id + parameters + prompt hash**, never a floating alias. Alias drift → `stale` | V11 | C5 |
| AM8 | Context package adds `expand_cost_tokens` per item, a `bundle_watermark`, and freshness-SLA hints | V15 | — |
| AM9 | Dependency edges typed `POINT` vs `PREDICATE` in the schema (equivalent to FOUND-01's predicate scope queries, clearer to implement) | Gemini §2.5 | — |
| AM10 | Keep `SUPERSEDED → successor`. Do **not** model per-principal revocation as a claim state; source retraction is a validity transition | V12 | — |

**Effect on DR-01:** unchanged (A-on-C). The amendments tighten the authorization and completeness semantics and add one concurrency counterexample. AM4 changes the conservative deny rule's *implementation* (region descriptors must be static), not its intent.

## 4. What the external review does not change

- E001a remains stopped for calibration reasons only (Order 003-R11). It is not evidence against reuse in either direction.
- No new empirical evidence was introduced. Cost-regime statements remain [EMP].
- The R01 quarantine (Order 007) is unaffected.
