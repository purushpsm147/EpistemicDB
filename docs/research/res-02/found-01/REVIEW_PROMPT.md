# Independent review prompt: FOUND-01 (paste as-is to a reviewer or model)

---

You are an independent, adversarial reviewer with expertise in database theory (relational model, provenance, incremental view maintenance, transaction isolation), logic and SMT, information theory, decision theory and LLM systems. Your job is to **find errors**, not to agree. Do not reward novelty claims. Distinguish a substantive result from a tautology. When you assert something, give a counterexample or a precise citation.

Source documents (if you can read them): https://github.com/purushpsm147/EpistemicDB/pull/12. The files are under `docs/research/res-02/found-01/`: `FOUNDATION.md`, `FORMAL_CORE_PART2.md`, `MVP_SLICE.md`, `SOURCES.md`, `proofs/`. Everything you need is also restated below.

## The problem

LLM agents repeatedly derive answers from tool and database reads (e.g. "Does anyone in department X have admin?"). They either re-derive at full cost every time, or reuse stored answers or summaries that may be stale, incomplete or unauthorized.

**Goal:** a knowledge store that maximizes *correct, authorized, useful answers per total token-equivalent cost*. The store must never present stale, incomplete, unauthorized or unverified knowledge as verified, and it must not "win" by abstaining. It is not required to be novel or to be a new database engine.

## Formal setup (as proposed)

- **Sources.** Each source i holds a finite relational instance D_i. It has a versioning regime: `snapshot` (reads at version v), `token` (a monotone counter per region), or `current` (no versions).
- **World.** The world W is latent. Open world: D_i ⊆ W. A *completeness contract* (R, authority, interval) asserts D_i|_R = W|_R. It is an input, never inferred.
- **Observation.** o = (source, query q, snapshot σ, result r, read-completeness ∈ {complete, truncated, filtered, unknown}, principal p). Empty results are observations.
- **Claim c.** It has a value function g_c over admissible states 𝒟 (encoding contracts, schema version and time model), *predicate* scope queries Q_c = (q₁ … q_k), and a derivation f_c with a version id.
- **Sufficiency.** ∀D ∈ 𝒟: g_c(D) = f_c(Q_c(D)).
- **Validity at σ′.** g_c(D@σ′) equals the stored value. This is about the source state, and about the world only on contract-covered regions.
- **Authorized serve.** p can read every region in the closure Reg*(c): own scope ∪ ancestors' scopes. Deny otherwise. This is policy.
- **Item kinds:** observation, derived, hypothesis, generated, conflict, unknown. The axes truth, evidence support, entailment, freshness, authorization and probability are kept separate.

## Claims to check (give a verdict for each)

1. **Theorem 1 (conditional reuse).** Assume:
   - A1 sufficiency;
   - A2 a fixed, deterministic f version;
   - A3 both states admissible;
   - A4 complete reads at one consistent snapshot per source (a consistent cut across sources if f combines them);
   - A5 equal scope answers;
   - A6 an authorized read.

   Then reuse is correct within scope and authorized. *Is the assumption list complete? Is anything hidden in A1/A3? The proposers admit the theorem is a composition tautology. Is anything else claimed that does not follow?*
2. **Counterexamples C1–C11.** Each claims a guarantee fails without one assumption:
   - C1 phantom insert, when record IDs are stored instead of predicate queries;
   - C2 open world, without a contract;
   - C3 permission-filtered reads;
   - C4 validity bit leaking to an unauthorized principal;
   - C5 rule/model version change;
   - C6 read skew across non-snapshot reads;
   - C7 lost change event;
   - C8 unreachable source;
   - C9 time-of-check to time-of-use;
   - C10 exact replay of a nondeterministic LLM derivation;
   - C11 a clock-dependent claim.

   *Are they valid and minimal? Are important failure modes missing?*
3. **Lemma L1 (region tokens).** If a token increments whenever the old **or** new version of a written tuple satisfies the region predicate (and the tuple changed), then an unchanged token implies an unchanged region (induction over writes, assuming no lost increments). L1a: an insert/delete-only token is unsound under updates that move tuples into the region. *Check both.*
4. **Lemma L2.** Tokens on a coarser region (R ⊆ R′) are sound but cause false invalidations. **Lemma L3:** re-reading every component of a join witness validates only *true* existential claims.
5. **Proposition II.1.** Materiality certificates generally need before/after deltas, not tokens. *Is this overstated?*
6. **Theorem 2 (claim graphs, early cutoff).** A child is valid if its own scope answers are unchanged and every parent value is unchanged, **all at one common snapshot or consistent cut**. T2a: parents validated at different snapshots can give a child that is true at no snapshot. *Check this, including the necessity claim.*
7. **Lemma L5.** The closure serve rule implies the served value is computable from p-readable data (sufficient, not necessary). *Does it ignore inference channels it should mention?*
8. **Proposition II.2.** For validators with costs c_i and independent conclusiveness probabilities q_i (with a terminal validator of q = 1), ascending c_i/q_i minimizes expected cost. *Check the exchange argument and the independence caveat.*
9. **Proposition 3.1.** A summary s fixed before the question, if non-injective on the support of X, loses information for some question: take x₁ ≠ x₂ with s(x₁) = s(x₂) and Y = 1[X = x₁]. *Check it, and check the claim that the information bottleneck I(X̃;X) − βI(X̃;Y) (Tishby–Pereira–Bialek 2000, Eq. 15, assuming a known p(x,y), §3) is conceptual, not operational, here.*
10. **Provenance and negation.** Semiring provenance was developed for positive queries. Negation needs dual indeterminates over a finite universe (Grädel & Tannen, arXiv:1712.01980, §1 p. 1, §2 p. 4, §3 p. 8). Hence an open-world negative claim's dependency object must be its predicate scope, not a set of tuples. *Check the inference.*
11. **Arithmetic (verify exactly, e.g. with Wolfram).** E[C_V] = C_w/k + C_v + (1−p)·C_r′ + ε_V·L against E[C_R] = C_r + ε_R·L.
    - (10000, 200, p = 0.8) → 2200.
    - (C_v = 200, C_r = 2800, p = 0.8) → 760.
    - (1500, 2800, 0.8) → 2060.
    - (1500, 2800, 0.3) → 3460.
    - Break-even p* = 15/28.
    - (C_w = 20, k = 1, C_v = 100, C_r = 150, p = 0.4) → 210 > 150.
    - Bayes: prior 0.1, likelihoods 0.9/0.1: one positive → 1/2; two independent positives → 9/10.
    - Second report copied with probability ρ, likelihood ratio (ρ + 0.9(1−ρ)) / (ρ + 0.1(1−ρ)): ρ = 1 → 1/2; ρ = 0.5 → 19/30.
    - Value of information: validate iff P(stale)·L ≥ C_v.
12. **Decision DR-01.** Adopt a deterministic evidence/claim/provenance logical model implemented on PostgreSQL + pgvector + a gateway library ("A-on-C"). Use typed uncertainty (none / interval / estimate-with-calibration / unknown) instead of a probabilistic database, and no custom engine. Confidence scores are stored only as empirical estimates with their method and calibration set; the calibration evidence is mixed (Guo et al. 2017; Kadavath et al. 2022; Tian et al. 2023). *Propose a simpler alternative that meets the goal if one exists. State what evidence would make DR-01 wrong.*
13. **Usefulness.** In which realistic workloads does this beat (a) plain vector RAG, (b) re-querying SQL every time, (c) exact replay of recorded queries with prompt caching? Where does it lose? *Critique the proposed metric (correct authorized useful answers per total token; an abstention is charged the fallback cost and counts as a non-answer).*

## Machine-checkable core (for SMT review)

```smt2
(set-logic UF)
(declare-sort State 0) (declare-sort Ans 0) (declare-sort Val 0)
(declare-fun q (State) Ans) (declare-fun f (Ans) Val) (declare-fun g (State) Val)
(assert (forall ((s State)) (= (g s) (f (q s)))))      ; A1
(declare-const D State) (declare-const D2 State)
(assert (= (q D) (q D2)))                               ; A5
(assert (not (= (g D) (g D2))))
(check-sat)                                             ; expected: unsat
```

The proposers also ran z3 finite models: C1, C2, C3, C5 and X1, X4, X5′, X7 (sat counterexamples); T1, C2′, X2, X3, X5, X6, X7′ (unsat). *Say whether the encodings capture the stated claims, or are weaker.*

## Required output

For each item 1–13, give:
- **Verdict:** correct / correct with fix / incorrect / unclear.
- **Reason:** with a counterexample or citation (state your source's read level).
- **Severity:** blocker / major / minor.

Then list:
- (a) missing assumptions;
- (b) missing failure modes;
- (c) the single biggest risk to practical usefulness;
- (d) the simplest viable alternative design.

Do not restate the documents. Be concise.
