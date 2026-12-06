# FOUND-01 — Foundation for a practical LLM-native knowledge store

- Director Orders 006/007 (foundation).
- **Order 008:** DR-01 accepted as a provisional prototype basis, with binding corrections.
- **Order 009:** utility-first sequencing PF0–PF4.

This is research/design only. It does not mandate an implementation and does not change E001.

## For the owner: what this adds, and when not to use it

**What it adds.** LLM agents keep re-deriving the same operational answers ("does anyone in X have admin?", "is S's database without a replica?") or retrieving old summaries that may be stale. The proposed contract keeps each answer as a **claim** linked to:
- the exact source reads (**observations**, including empty results) that support it;
- the derivation version that produced it;
- the predicate **scope** it depends on (global, or only what one viewer can see);
- who may see it.

It hands the LLM a **budgeted package** whose items say:
- what kind of thing each one is (observed, derived, hypothesis, generated, conflict, unknown);
- whether it was checked, against which named source snapshot and within what scope;
- whether absence means "not in this source" or "not in the world" (the latter only with a completeness contract);
- where the evidence conflicts;
- how to expand to the originals.

The agent decides what to do with that; the store does not plan. Model-generated text is never promoted to fact.

**First question to answer (PF1):** does this representation actually help a real LLM avoid confident unsupported answers, compared with conventional SQL/RAG output carrying the *same* facts? If it does not, the contract is simplified to conventional metadata.

**What it does not do.** It does not guarantee world truth. It is not a new database engine. It does not authorize actions.

**When not to use it.**
- Cheap, fast-changing lookups (one indexed SQL query): just query.
- Static document Q&A: plain RAG suffices.
- Sources with no snapshots or contracts: only the labelling helps.

## Documents

| File | Content |
|---|---|
| [FOUNDATION.md](FOUNDATION.md) | Operational definition and **Order 009 boundary**; kinds and axes; formal core (three completeness notions, scope/dependency edges, derivation identity, Theorem 1 with A0–A6, validator classes, 12 counterexamples incl. C12 write skew); provenance and negation; nondeterminism and input preservation; **§2.7 scope/authorization/disclosure contract**; information theory; corrected cost accounting; DR-01 |
| [FORMAL_CORE_PART2.md](FORMAL_CORE_PART2.md) | Validator soundness with the **token obligations** (PF2 requirements); witness/materiality as value proofs; source capabilities; claim graphs and consistent cuts; authorization closure (value-computability, not full noninterference); validator ordering |
| [S0_FIXTURES.md](S0_FIXTURES.md) | **PF0:** hand-checkable fixtures freezing AC1–AC13 and the Order 009 categories, incl. paired hidden-world authorization tests |
| [PF1_PILOT_PLAN.md](PF1_PILOT_PLAN.md) | **PF1 plan only:** 50 paired tasks, arms A/B/C with matched information, four-field schema, frozen oracle tuples, deterministic per-repeat classification and joint aggregation, integer criteria, staged S0/S1/S2, 3 example packages, route per ENG-01 note (no approval requested) |
| [MVP_SLICE.md](MVP_SLICE.md) | Schema and invariants I1–I9, labels and transitions, operations, corrected LLM package example, **milestones PF0–PF4** (replacing S1/S2), acceptance and baselines, PF2 task list and caps, triggers |
| [REVIEW_GEMINI_VERIFICATION.md](REVIEW_GEMINI_VERIFICATION.md) | Verification of the owner-supplied Gemini review (AM1–AM16; decided in Order 008) |
| [REVIEW_PROMPT.md](REVIEW_PROMPT.md) | Problem statement for an independent reviewer (historical) |
| [APPENDIX_R01_ERRATA.md](APPENDIX_R01_ERRATA.md) | Binding Order 007 qualifications of R01 P1–P6 and source quarantine |
| [SOURCES.md](SOURCES.md) | Source-verification map with read levels and exact locations |
| [proofs/](proofs/) | `reuse_soundness.smt2` (unsat); `check_core.py` 16/16; `check_extensions.py` 9/9; `check_gemini.py` 16/16. These are finite-model/arithmetic sanity checks, not proofs of an implementation. Unchanged in this pass |

## Order 008/009 integration checklist (for the PF0 decision)

| Item | Decision | Where integrated |
|---|---|---|
| AM1 three completeness notions; lagged replica = labelled historical only | Blocking | FOUNDATION §2.1; MVP §1 (`replica_watermark`, `absence_level`), I3; S0 F01, F02, F07 |
| AM2 global vs viewer scope; identity incl. policy/schema; no promotion; no world negative without contract | Blocking | FOUNDATION §2.7(1); MVP I4, §4 example corrected; S0 F03 |
| AM3/AM4 static deny descriptors; principal-partitioned reuse; transitive reauthorization of deps/representations/handles/metadata/cache; no hidden ids/counts/reasons/diagnostics; generic deny; residual channels documented; RLS alone insufficient, no owner/`BYPASSRLS`; authorization point; no revocation after disclosure | Blocking | FOUNDATION §2.7(2–8), Def. 2.2; Part II §5 (L5 qualified; E001a §5.3 correction); MVP I6, `policy_region`; S0 F03, F15, F15-revoke |
| AM5 C12 write skew; read-only advice valid@named snapshot; later write gating needs SERIALIZABLE for all writers or a proved lock protocol; external TOCTOU separate | Blocking | FOUNDATION C12, §2.7(9); MVP I8; S0 F17 |
| AM7 immutable derivation/template/rule/schema identity; alias ≠ determinism; unknown snapshot labelled | Blocking | FOUNDATION §2.2 (Derivation), A2; MVP §1 `derivation`; S0 F09, F12 |
| AM9 POINT/PREDICATE edges with semantics, parameters, source, scope; negative/aggregate scopes incl. insertions/moves/expiry | Blocking | FOUNDATION §2.2; MVP `dependency_edge`, I1; S0 F04–F06, F10, F14, F18 |
| AM11 input preservation ≠ entailment ≠ truth; replay never validates generated inference | Blocking (narrow) | FOUNDATION §2.6; MVP I5, labels; S0 F09 |
| AM12 core: preserve conflicts and unknowns; expand or abstain; no silent pick; no unauthorized conflict signal; budget → qualified unknown | Blocking (core) | FOUNDATION §2.7(4); MVP I9, `contradictions`; S0 F08, F08b, F08c, F20 |
| AM14 baselines incl. exact replay **with reuse**; denominators; minimum coverage; zero answered ≠ success; fixture correctness separate | Blocking (baseline) | MVP §6; PF1 §4 (coverage floor) |
| AM15 hard stop on any leak or silent invalid claim | Blocking (only) | MVP §8; PF1 §5 |
| AM16 corrected accounting under common conditional costs; general pass/fail form; freshness vs inference error | Blocking | FOUNDATION §4 |
| Correction 1: A0 premise; immutable canonical receipt and semantics; value equality ≠ truth; validator split; replay not "always"; no-cut → historical/unknown; delta feed sufficient not necessary; negation claim limited | Blocking | FOUNDATION Theorem 1, validator tables, §2.5; Part II L3, II.1, T2a |
| Correction 2: single PostgreSQL source; token transactionality/epochs/rollback/moves/bulk/DDL/bypass; canonical equality, hashes as assumptions; no cross-source cut; tokens ≠ completeness; ETag ≠ snapshot | Retained as **PF2 requirements** (Order 009: not PF0/PF1 blockers) | Part II §1 token obligations; MVP §5, §6 (PF2-only fixtures), §7 |
| Correction 3: frozen AC1–AC13 with paired hidden-world tests, rule version, wrong derivation, missing scope, generated not promoted, budget with pinned counter, cross-source labels, no dropped inaccessible ids, contractor example | Blocking | S0 §0–§7; MVP §4 |
| AM6, AM8, AM10, AM13, advanced AM12/AM14/AM15/AM16 | Follow-ups | MVP §9 |
| Order 009: boundary; PF0–PF4 replacing S1/S2; PF1 plan with routes and caps | Required | FOUNDATION §1, §5; MVP §5; PF1_PILOT_PLAN |
| **Order 010 erratum 1:** required evidence from static request scope + static source contract only; source-scoped observation vs global `unknown`, identical in paired hidden worlds | PF0 freeze condition | FOUNDATION §2.7(4); S0 §0 (static source contract), F08c-src, F08c-glob |
| **Order 010 erratum 2:** complete viewer slice ≠ truncated read; world absence needs certified current world coverage | PF0 freeze condition | FOUNDATION §2.7(11); S0 F03b-trunc, F03b-complete |
| **Order 010 erratum 3:** `MIN_ENVELOPE` out-of-band failure, independent of hidden data | PF0 freeze condition | FOUNDATION §2.7(10); S0 §0, F16b |
| **Order 010 PF1 fixes + coordination 1–7:** four-field schema without rationale; categorical scope + `@current`/`@historical` encoding; frozen tuple format with citation semantics; UNSAFE regardless of status; INVALID set; joint per-repeat aggregation (PF = any_unsafe ∨ any_invalid), denominators N=50 and N_ans=20, floor 14, margin max(3, ⌈F_B/2⌉); staged S0/S1/S2 rules; per-row side ids; expansion caps per repeat; B/C examples carry facts both ways; A diagnostic; route per ENG-01 note and AWS addendum, prior $60 proposal withdrawn | PF1 plan fixes | PF1_PILOT_PLAN §1–§8; S0 F08 |

## Decision in one line

The **deterministic evidence/claim/provenance contract on conventional components** ("A-on-C") is accepted as a provisional basis. **Utility comes first:** PF1 tests whether the representation helps a real LLM, before any store or caching is built.
