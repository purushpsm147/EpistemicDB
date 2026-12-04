# FOUND-01 — Foundation for a practical LLM-native knowledge store

Director Order 006 (with the Order 007 qualifications). This is research/design only: it does not mandate an implementation and does not change E001.

## For the owner: what this adds, and when not to use it

**What it adds.** LLM agents keep re-deriving the same operational answers ("does anyone in X have admin?", "is S's database without a replica?") or retrieving old summaries that may be stale. The proposed store keeps each answer as a **claim** linked to:
- the exact source reads (**observations**, including empty results) that support it;
- the derivation version that produced it;
- the predicate **scope** it depends on;
- who may see it.

On each reuse it either:
- re-checks cheaply and says **`valid@σ`** (checked against source version σ, within the stated scope);
- shows the **counter-evidence** that broke the claim (e.g. the newly added employee);
- or says plainly that it cannot answer within the contract (**`unknown`**, **`historical@σ`**, deny).

It hands the LLM a **budgeted context package** whose items carry a kind (observed, derived, hypothesis, generated, conflict, unknown) and an expand link back to originals. Model-generated text is never promoted to fact by default.

**What it does not do.** It does not guarantee world truth. It guarantees only "f(O) still holds at σ, within declared scope, under stated assumptions". A claim about the world outside a source needs an explicit completeness contract from someone who knows. It is not a new database engine: the proposal is a logical model + gateway over PostgreSQL (+ pgvector).

**When not to use it.**
- Cheap, fast-changing questions (one indexed SQL query; WE3): just query.
- Static document Q&A: plain RAG suffices.
- Sources that expose no versions, snapshots or change feeds: validation reduces to re-derivation, so only the labelling helps.

## Documents

| File | Content |
|---|---|
| [FOUNDATION.md](FOUNDATION.md) | Operational definition; kinds and axes; formal core (state, scope, sufficiency, Theorem 1 with assumptions, 11 counterexamples); provenance and negation; nondeterminism; information theory and probability; cost decisions with 4 worked examples; alternatives matrix; decision record DR-01 |
| [FORMAL_CORE_PART2.md](FORMAL_CORE_PART2.md) | Owner-requested continuation: validator soundness (region tokens L1/L2, witnesses L3, materiality needs deltas II.1); source capability hierarchy; claim graphs with consistent cuts and early cutoff (Theorem 2); authorization closure (L5); validator ordering (II.2) |
| [REVIEW_GEMINI_VERIFICATION.md](REVIEW_GEMINI_VERIFICATION.md) | Independent verification of an owner-supplied Gemini review (full 28-page document): 30 claims checked, 16 proposed amendments (AM1–AM16) pending director acceptance |
| [REVIEW_PROMPT.md](REVIEW_PROMPT.md) | Self-contained problem statement and checklist for an independent reviewer (paste-ready) |
| [MVP_SLICE.md](MVP_SLICE.md) | Schema and invariants, state machine, operations, LLM-facing contract, staged MVP, 12 acceptance fixtures, first vertical slice (~8 engineering days, $0), stop/simplify triggers |
| [APPENDIX_R01_ERRATA.md](APPENDIX_R01_ERRATA.md) | Binding Order 007 qualifications of R01 P1–P6 and source quarantine |
| [SOURCES.md](SOURCES.md) | Source-verification map with read levels and exact locations |
| [proofs/](proofs/) | `reuse_soundness.smt2` (unsat); `check_core.py` (z3 counterexamples + exact arithmetic; 16/16 PASS); `check_extensions.py` (Part II; 9/9 PASS); `check_gemini.py` (external-review verification; 16/16 PASS) |

## Decision in one line

Adopt the **deterministic evidence/claim/provenance logical model on conventional components** ("A-on-C"). Use typed uncertainty instead of a probabilistic engine for now, and no custom engine unless the vertical slice measures a need.
