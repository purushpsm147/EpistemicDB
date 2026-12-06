# FOUND-01 — Mathematical foundation for a practical LLM-native knowledge store

**Order:** Director Order 006, with the Order 007 qualifications · **Role:** RES-02 · **Branch:** `research/res-02-found-01` from `main` @ `9c4e096` (Constitution v0.1) · **Date:** 2026-12-04

**Status:** research/design proposal for director review. This is not an implementation mandate, not a protocol, and not a change to E001.

**Tags.**
- **[EST]** an established result from a cited source (read level in `SOURCES.md`).
- **[DER]** derived here; the proof sketch is given. Toy instances are machine-checked in `proofs/`.
- **[EMP]** a claim that needs empirical verification.
- **[POL]** a policy choice, not a theorem.

Unreviewed R01 propositions are **not** used as facts. Where this document relies on R01 material it restates it under the Order 007 qualifications (`APPENDIX_R01_ERRATA.md`).

Companion files:
- `MVP_SLICE.md`: schema, API, examples, staged plan, acceptance tests.
- `SOURCES.md`: source-verification map.
- `proofs/`: z3/SMT-LIB checks and exact arithmetic (16/16 pass).
- `README.md`: owner-facing summary.

---

## 1. What "LLM-native" means operationally

**Definition 1.1 (LLM-native, operational).** A knowledge store is *LLM-native* for this project iff:
- **(R1)** it can return to a probabilistic consumer a **context package** that fits an explicit token budget B;
- **(R2)** every item in the package carries a machine-readable **kind**, **validity status**, **as-of snapshot**, **scope** and **authorization basis**, plus a handle that expands it to its originals;
- **(R3)** it accepts model-generated statements **without promoting them** to observed or verified status.

Embeddings, natural-language query interfaces or a model running inside the engine are neither necessary nor sufficient.

**Boundary (Order 009, binding).**
- The store exposes:
  - authorized evidence;
  - claim kind and entailment status;
  - explicit source or viewer scope;
  - snapshot and age;
  - read, ingestion and world completeness;
  - conflicts;
  - unknown or stale scopes;
  - safe expansion handles.
- It may optimize its own retrieval, validation and representation.
- **The agent owns** goal-directed investigation, tool choice and next actions.
- v1 has **no** autonomous planner, no runtime value-of-information investigation policy, no probabilistic inference engine and no automatic materiality synthesis.
- Gap and conflict metadata are themselves authorized items (§2.7).
- Unknown, conflict, scope and expand are *declarative* outputs. What to do with them is the agent's decision.

**Why this definition, and not "truth for LLMs".** An autoregressive model defines P_θ(y | x) = ∏_t P_θ(y_t | x, y_<t). That is just the chain rule applied to the model's string distribution [EST, elementary]. It is a distribution over continuations, not over world states.
- *Calibration* is a frequency property over a reference distribution of questions [EST: Guo et al. 2017 define and measure it; modern networks found miscalibrated].
- Evidence on LLMs is mixed and distribution-bound:
  - Larger models are "well-calibrated on diverse multiple choice and true/false questions when they are provided in the right format" [Kadavath et al. 2022, abstract; §3.3 "RLHF Policy Miscalibration Can Be Remediated with a Temperature Tuning"].
  - For RLHF models, "verbalized confidences … are typically better-calibrated than the model's conditional probabilities", "often reducing the expected calibration error by a relative 50%" [Tian et al. 2023, abstract].
- **Consequence [POL]:** a confidence score is stored only as an *empirical estimate with its method and calibration set*. It is never stored as the probability that a specific claim is true, and never used to promote a claim's kind.

**Six item kinds, and why they are kinds and not probabilities.**

| Kind | Produced by | What the system asserts | Example |
|---|---|---|---|
| `observation` | a receipted read | "source s returned r for query q at snapshot σ, completeness κ, under principal p" | `q = SELECT … WHERE dept='X' AND admin` returned ∅ at directory@v812, κ=complete |
| `derived` | registered deterministic derivation f (pinned version) over observations | "c = f(O)", checkable | "No employee in X has admin, per directory@v812" |
| `hypothesis` | a stated probabilistic or statistical model | "P(c) ∈ [a, b] under model M with assumptions …" | "Replica lag > 5 min with p ∈ [0.6, 0.8] (model M, calibration set K)" |
| `generated` | an LLM or human, unverified | "someone asserted c" (only that) | an agent's summary sentence |
| `conflict` | detection of jointly inconsistent claims | "claims {c₁, c₂} cannot both hold under scope S" | HR says hired 12-01; directory has no record |
| `unknown` | a query whose required scope is not covered | "the store cannot answer c within the contract" | absence over a source without a completeness contract |

**Six separated axes (never collapsed into one score).**

| Axis | Question | Who decides |
|---|---|---|
| world truth | is c true of the world? | latent; never asserted by the system |
| evidence support | do receipts exist that support c? | the observation store |
| entailment | does f(O) = c hold? | a deterministic check |
| freshness | do the observations still hold at the serve snapshot? | validators (§2.3) |
| authorization | may p read c and everything c reveals? | a policy engine at serve time |
| probability | under which model, and how calibrated? | only for `hypothesis` |

**Actual workloads, and what plain SQL or vector RAG already does.**

| Workload | Plain SQL | Plain vector RAG | What is missing (candidate value) |
|---|---|---|---|
| Agent tool use (re-asking the same operational questions) | Correct if the agent re-queries; pays derivation each time | Retrieves stale answers with no freshness | Reuse with an explicit freshness and validity status |
| Incident investigation (multi-source, time-critical) | Per-source queries; no cross-source claim record | Finds runbooks | Claim → evidence links; counter-evidence when a source changes |
| Long-lived agent memory | — | Similarity recall; no validity | Kinds; supersession; expansion to originals |
| Enterprise policy reasoning ("who has admin?") | Correct for one database | Wrong when stale | Scoped absence with explicit completeness basis; deny when scope is unreadable |
| Static document QA | — | **Sufficient** | Nothing: do not use this store (§4, WE3) |

---

## 2. Formal core

### 2.1 State, sources and snapshots

- **Sources** i ∈ I. Source i holds a finite relational instance D_i(t) over schema 𝒮_i, in the relational model [EST: Codd 1970].
- Each source declares one **versioning regime**:
  - `snapshot`: reads at a version v return D_i@v;
  - `token`: a monotone token τ_i(R) per region R, which changes whenever the region's content changes;
  - `current`: reads return D_i(t_read), with no version.
- **World** W(t): latent. Sources are *available* states. Under the open-world reading, D_i ⊆ W on each relation [EST: the partial-database view of Razniewski & Nutt 2011 §3.2; detailed citations quarantined per Order 007].
- **Three distinct completeness notions (AM1, Order 008).** No one of them implies another.
  - **(K-read) Read completeness.** The scope query was answered completely (no truncation or filtering) at a *named source snapshot* σ_i. It supports `absent_in_source@σ_i`.
  - **(K-ingest) Replica ingestion watermark.** If the store serves a replica, the replica corresponds to source version v up to watermark w. A lagged replica supports only a labelled historical source-version claim, and only with a known correspondence. A flag never implies a caught-up, current or world-level state.
  - **(K-world) Completeness contract** κ_i = (R, a, [t₁, t₂]). Authority a asserts D_i|R = W|R for region R (a selection over a relation) during the interval. A contract is an **input**, never inferred from data [DER: see the toy check C2/C2′; sufficient, not necessary: Order 007 P2/P3]. Only K-world supports `absent_in_world`.

### 2.2 Observations, scope, claims

- **Query** q ∈ L_i, e.g. relational algebra or SQL. **Observation** o = (i, q, σ, r, κ̂, p), where:
  - σ is the snapshot (v, τ or t_read);
  - r = q evaluated at σ;
  - κ̂ ∈ {`complete`, `truncated`, `filtered`, `unknown`} is the read-completeness flag;
  - p is the reading principal.
- **Scope** of a claim: a finite tuple of **scope queries** Q_c = (q₁ … q_k), each over one source, plus the time variable t if the claim is time-dependent.
  - **Empty answers count as observations.** The scope is the *predicate*, not the records it returned.
  - **Dependency edges (AM9).** An edge is typed `POINT` (one identified row) or `PREDICATE`. Each edge records:
    - the query semantics: bag or set, ordering, NULL handling, collation, and time zone and clock where relevant;
    - bound parameters;
    - source id and named snapshot;
    - scope identity (§2.7).
  - **Negative and aggregate scopes** cover *possible* insertions, deletions and moves into or out of the region, plus expiry and time dependencies, not only the recorded rows.
- **Claim template**: a value function g_c : 𝒟 → V over the admissible class of states 𝒟. 𝒟 encodes the assumptions: the contracts, the schema version and the time model.
- **Derivation**: f_c with version id ver(f_c). **Identity (AM7)** is immutable and covers:
  - template/rule/code hash and SQL view text;
  - schema version;
  - canonical parameters;
  - where applicable, the model and prompt identity.
  
  A floating model alias is **not** a deterministic identity. If the provider snapshot is unknown, it is recorded as `unknown`. A generated output is never promoted on the basis of a pinned model alone.

**Definition 2.1 (Sufficiency).** (Q_c, f_c) is *sufficient* for g_c on 𝒟 iff ∀D ∈ 𝒟: g_c(D) = f_c(q₁(D), …, q_k(D)). This is the deterministic analogue of a sufficient statistic: the claim depends on the state only through Q_c [DER; analogy only].

**Definition 2.2 (Authorized read).** A serve of claim c to principal p is *authorized* iff readable(p, R, π) holds for every **static policy region descriptor** R in the closure Reg*(c) (own scope ∪ ancestors' scopes; FORMAL_CORE_PART2 §5), under the policy version π read at the authorization point (§2.7).
- It is independent of who derived c.
- The full serve and disclosure rules are in §2.7 [POL: conservative deny; a policy, not a theorem, per Order 007 P6. It is a value-computability argument, not full noninterference].

### 2.3 Validity and the reuse theorem

**Definition 2.3 (Valid at σ′).** A stored claim (c, value v, observations O at σ) is *valid at σ′* iff g_c(D@σ′) = v. Validity is a property of the source state at σ′, **not** of the world. It becomes a world-truth statement only on regions covered by completeness contracts.

**Theorem 1 (conditional soundness of deterministic reuse) [DER; the core step is machine-checked in `proofs/reuse_soundness.smt2`, unsat].**

Assume:
- **A0 correct stored value (Order 008, correction 1):**
  - The stored value is v = f_ver(Q(D@σ)), computed by the correct registered derivation or checker.
  - It is held in an **immutable canonical receipt** with exact scope semantics (bag/order/NULL/collation/time).
  - Registration re-derives v from the receipt, or checks it, before the claim is published.
- **A1 sufficiency:** (Q_c, f_c) is sufficient for g_c on 𝒟.
- **A2 fixed derivation:** ver(f_c) is unchanged (identity per AM7) and f_c is deterministic.
- **A3 admissibility:** D@σ, D@σ′ ∈ 𝒟 (contracts hold at both snapshots, same schema version, time inputs included in Q_c).
- **A4 sound observation:** every scope query was answered with κ̂ = complete, against one consistent snapshot per source. If f combines several sources, a consistent cut is also required.
- **A5 equal observations:** q_j(D@σ′) = q_j(D@σ) for all j, under **exact canonical equality**.
  - It may be established by exact replay.
  - A hash comparison adds a collision-resistance *assumption*; it is not mathematical equality.
  - A token is an optimistic invalidator whose semantics must imply equality (FORMAL_CORE_PART2 L1).

Then g_c(D@σ′) = v. Adding **A6** (authorized read at serve time, §2.7) makes the serve both correct-within-scope and authorized. **The conclusion is equality of values. It is not factual truth, and not faithfulness of a natural-language formalization.**

*Proof.* g(D′) = f(Q(D′)) = f(Q(D)) = g(D). ∎

**This is a tautology of function composition.** It is *not* a proof that any system is sound. All engineering and scientific content lies in **establishing A0, A1 and A3–A6 cheaply and honestly**.

**Theorem 1 is sufficient, not necessary [EST via Order 007 P4/P5].** A claim can stay true even when A5 fails:
- a materiality argument applies (the update is irrelevant to g);
- a compensating write occurs;
- a fresh recomputation agrees.

**Validators (corrected per Order 008, correction 1).** They split into two classes.

*(a) Establishing A5: exact equality of the observations.*

| Validator | Sound when | Cost driver |
|---|---|---|
| exact replay | the replayed reads are **complete, authorized and taken at one consistent snapshot** (A4), compared under exact canonical equality. Not "always" | Σ cost(q_j) |
| token / version | the token is transactional, monotone and never reused (restore/reset/wrap starts a new epoch, which invalidates); every relevant write is covered; token and data are read in the same snapshot (FORMAL_CORE_PART2 L1). It is an optimistic invalidator, never proof of source completeness | one token read per region, plus write-side overhead |

*(b) Proving the claim value directly, without A5.*

| Validator | Sound when | Cost driver |
|---|---|---|
| witness re-check | g is preserved under insertion and the stored value is "true" (existential claims). It establishes g(D′) = v, not equality of observations | O(witness size) + access + rule cost (Order 007 P5) |
| materiality certificate M | M(D, D′) ⇒ g(D) = g(D′) is proven for the template (irrelevant-update theory, IVM) | per template |
| recompute **and compare** | the recompute meets A0/A4 at σ′. A recompute alone yields a *new* value; it establishes equality with the old one only when the two are compared | replay + inference |

**When no guarantee is available:**
- (i) A5 fails and no direct proof applies → recompute (a new claim at σ′).
- (ii) f is nondeterministic and has no checker (§2.6) → the item stays `generated`.
- (iii) **No consistent cut is available.** Example: a `current`-only multi-call source (cf. E001a §4.3a). The output is a labelled `historical@σ` claim or `unknown`, **not** an automatic recomputation guarantee: a recomputation has the same problem.
- (iv) The scope was never declared (latent dependency) → `unknown`.

### 2.4 Minimal counterexamples for each unjustified guarantee

Each row names the guarantee people tend to assume, the assumption whose absence breaks it, and the minimal counterexample. Rows marked "z3" are machine-checked in `proofs/check_core.py`.

| # | Unjustified guarantee | Broken assumption | Minimal counterexample | Repair (status) |
|---|---|---|---|---|
| C1 | "Recorded rows unchanged ⇒ claim unchanged" (phantoms) | A1: record IDs are not sufficient for absence | Claim "no admin in X"; recorded rows e₁, e₂ unchanged; e₃ inserted with admin (z3: **sat**) | Scope = predicate query; replay it or read a region token (z3 T1: **unsat**) |
| C2 | "Absent from source ⇒ absent from world" (negative claims) | A3: no completeness contract | Directory lags HR: available state satisfies the claim, the world does not (z3: **sat**). With region equality the gap disappears (z3 C2′: **unsat**) | Status `derived` *per source*; world-level only with a contract; otherwise serve the scoped claim |
| C3 | "No rows visible ⇒ none exist" | A4: κ̂ = filtered (silent row-level filtering) | p₀ sees no admin; a hidden partition has one (z3: **sat**) | Filtering must be flagged; a filtered read cannot support absence. **A flag alone is not source completeness** (Order 007). The result is at most a **viewer-scoped** claim, never promoted (§2.7) |
| C4 | "A verdict to p′ is harmless" | A6 | Low-privilege p′ learns a bit about unreadable rows from "still valid" | Deny from **static** policy descriptors when Reg*(c) is not readable by p′; generic indistinguishable response (§2.7) [POL]. Exceptions such as public tautologies or authorized declassification exist |
| C5 | "Same inputs ⇒ same conclusion" across rule or model updates | A2 | Rule "owner ⇒ admin" added: same observations, different claim (z3: **sat**) | Claim key includes ver(f). A version change sets status `stale` |
| C6 | "Each query was correct, so the combination is" | A4 consistent snapshot | Total = Σ accounts read at t₁ and t₂ with a transfer in between: the result corresponds to no single state (read skew; cf. phenomenon A5A in Berenson et al. 1995 §4) | Snapshot or consistent-cut reads, else recompute within one snapshot |
| C7 | "Token unchanged ⇒ content unchanged" with change feeds | A5 via token | A CDC event is lost; the token does not advance; the content did change | Gap-detecting sequence numbers. On gap → `unverifiable` → recompute or abstain |
| C8 | "Source unreachable ⇒ last value still current" | A5 unestablishable | Partition from the source during an incident | Serve as `historical@σ` (labelled, if authorized) or abstain. Never `valid@now` |
| C9 | "Validated ⇒ correct when acted on" | Time-of-check to time-of-use | Admin granted between the serve and the action | Fences shrink the window; only source-side transactions close it. Label `valid@σ`, not `valid@now` |
| C10 | "Exact replay validates an LLM conclusion" | A2 (nondeterministic f) | The model misread row 212; replay returns identical bytes | Checker over a formal φ_c (sufficient, not necessary), or kind `generated` |
| C11 | Time-dependent truth | A3 time model | "No overdue invoice": no write occurs, but the clock crosses a due date | Include t in Q_c via an expiry (E001a §4.1) |
| C12 | "Each claim was valid on the snapshot, so acting on all of them is safe" (write skew; AM5) | Claims used to gate writes | Two 60k approvals each validated on the same snapshot against a 100k cap; both commit, giving 120k (Berenson et al. §4.2, Table 4: snapshot isolation allows A5B; z3 G4: **sat**) | PF0–PF2 serving is **read-only advice valid@named snapshot**, never an action authorization. Later same-database write gating requires transactional revalidation under SERIALIZABLE with retries for **all** participating invariant writers, or a proved lock protocol. External-action time-of-check/time-of-use is separate. There is no generic SSI guarantee across services |

### 2.5 Alternative derivations, provenance and negation limits

- **Positive claims.** Semiring provenance records *all* derivations of a positive query answer. A positive claim therefore stays supported while **any** derivation survives, which is truth-maintenance-style multiple justification [EST: Green et al. 2007 [META]; Grädel & Tannen 2017 §1, p. 1: "Semiring provenance was originally developed for positive database query languages"].
- **Negative claims.** "Difference/negation cause problems" for this approach [Grädel & Tannen §3, p. 8]. Their extension uses dual indeterminates for negative facts and depends on a fixed **finite universe**: "the finiteness of the universe A of ground values will be essential" (§2, p. 4).
- **Consequence [DER], limited to the cited construction (Order 008):** within the Grädel–Tannen construction, tuple-level provenance of an absence claim is defined relative to a fixed finite universe, i.e. relative to a completeness contract. This is not a claim that every possible provenance formalism is impossible under the open world. **Under the open world, the right dependency object for a negative claim is its predicate scope query, not a set of tuples.** This is why Q_c is defined intensionally.
- **Closed world vs open world.**
  - Under the closed-world assumption (Reiter 1978 [META]) absence in the source entails absence in the world, by fiat.
  - Under the open world it entails only absence *in the source*.
  - The store must make the regime explicit **per region** (contract present or absent) rather than globally.

### 2.6 Nondeterministic derivations (LLMs)

When f is an LLM call, A2 fails and Theorem 1 does not apply. Two sufficient options:
- **(i) Checker.** Store a formal φ_c with a deterministic checker Chk such that Chk(O) = accept ⇒ φ_c(O). Re-validation then uses Theorem 1 with f := Chk.
- **(ii) Trusted derivation by construction.** E.g. the LLM only emits SQL, and the SQL result is the claim.

Otherwise the item remains `generated`. The step from a natural-language statement to φ_c is not verified by any of this. The fidelity of that translation is an **[EMP]** question.

**Input preservation is not entailment (AM11, narrow).**
- A `generated` item may carry `inputs_unchanged@σ`: its scope answers are unchanged and its recorded model/prompt identity is known. This is a *freshness* label only.
- Entailment stays `unverified`, and truth is not asserted.
- **Exact replay of generated text never validates its inference.**
- PF0 uses only labelled, stored generated fixtures. Experiments that cache expensive LLM outputs are deferred.

### 2.7 Scope, authorization and disclosure contract (AM2–AM5, Order 008; binding)

1. **Scope identity (AM2).** Every claim carries scope = (kind ∈ {`global`, `viewer(p)`}, Q_c with bound parameters, source ids and named snapshots, policy version, schema version).
   - A viewer-scoped claim is computed over p's authorized slice and labelled "within what p can read". It is **never** silently promoted to a global, `absent_in_source` or `absent_in_world` claim.
   - Scope cannot change during reuse. A different principal visibility class, policy version or schema version means a new derivation.
   - There is no world-level negative claim without a trusted scope (K-world) contract.
2. **Denial from static descriptors (AM4).** Deny decisions use static, policy-level region descriptors (e.g. partition ACLs). They never use data-dependent membership such as "partitions that currently contain matching rows"; that leaks existence (z3 G5).
3. **Reauthorize at serve (AM3).** At serve time, reauthorize:
   - the full transitive dependency closure;
   - every representation;
   - every expand and contradiction handle;
   - every metadata field (gap, conflict, staleness and completeness labels);
   - any cached response.
4. **Disclosure limits (AM3).**
   - Never return hidden ids, counts, status, denial reasons, or hit/miss or validation-path diagnostics.
   - An unauthorized request gets a **generic, indistinguishable** response (deny or `unknown`, as the contract specifies), identical whether or not hidden data exists.
   - A gap or unknown notice may name only static policy descriptors the principal is permitted to know.
   - **Which evidence is "required" is decided only from the authorized static request scope and the static source contract, never from whether hidden data exists (Order 010 erratum 1).**
     - The static source contract lists the sources registered as authoritative for a fact (e.g. `tier(A)`: CRM and billing).
     - A **source-scoped request** ("what does CRM record?") may receive a source-scoped observation, whatever other sources contain.
     - A **global-resolution request** ("what is A's tier?") receives `unknown` whenever any registered authoritative source lies outside the principal's static access. This holds identically whether or not that source agrees or conflicts.
     - If the authorized required evidence does not fit the budget, the output is a qualified `unknown`, never a misleading partial claim (AM12). This decision depends only on visible data.
5. **Cache partitioning (AM3).** Reuse entries are partitioned by principal by default. They are shared only across principals with *proven* identical effective visibility and policy context.
6. **Residual channels.** There is **no** claim of full timing or resource noninterference. Tests cover observable payload, status, counts, ordering, cache path and timing where feasible. Remaining channels are documented, not denied.
7. **Enforcement.** Row-level security alone is insufficient.
   - The gateway enforces this contract.
   - Serving roles are never table owners and never hold `BYPASSRLS`.
   - Direct database access that bypasses the gateway is out of contract.
8. **Authorization point.** The decision is taken inside the serve transaction, against the policy version read in that transaction, immediately before the package is released. **Revocation after disclosure cannot be undone and is not promised.**
9. **Read-only advice (AM5).** PF0–PF2 claims are advice `valid@σ` (a named snapshot), not action authorizations (C12).
10. **Minimum envelope (Order 010 erratum 3).** A budget is checked against a fixed constant `MIN_ENVELOPE`: the size of the generic `unknown` envelope, computed from static fields only (S0 §0).
    - If the budget is below `MIN_ENVELOPE`, the request fails **out-of-band**, before any data access, with the constant transport error `budget_below_minimum`.
    - This failure depends only on the budget and the constant. It is never a data-bearing response, and it is identical in every hidden world.
11. **World-level absence requires certified current world coverage.** It needs all of the following; empty rows alone are never enough:
    - a valid K-world contract for the region;
    - static access by the principal to every partition the contract covers;
    - a snapshot that is current within the contract's validity.

---

## 3. Information-theoretic and probabilistic assessment

**3.1 Task-conditioned relevance.** For a future task T with target answer Y, a context compiler picks Z = compile(K, T, B, p) from store K under token budget B and principal p. Its objective:

    maximize E[U(answer_θ(Z, T))] − λ·cost(Z)   subject to  |Z|_tokens ≤ B,  authorized(p, Z)

The information bottleneck L = I(X̃; X) − β I(X̃; Y) is the right *conceptual* trade-off [EST: Tishby, Pereira & Bialek 2000, Eq. (15), §3.1, p. 9]. **It is not operational here.** The method "assumed … that we have access to the joint distribution p(x, y)" (§3, p. 8). For future agent questions, p(x, y) is unknown when the summary is written. *Placement* inside the budget also matters: performance "significantly degrades when models must access relevant information in the middle of long contexts" [Liu et al. 2024, abstract]. The compiler therefore orders items and does not merely select them [EMP for our workloads].

**Proposition 3.1 (no universally sufficient summary) [DER].** Let a summary s : X → Z be fixed before the question is known.
- If s is not injective on the support of X, there is a question Y with I(s(X); Y) < I(X; Y).
- *Proof:* take x₁ ≠ x₂ with s(x₁) = s(x₂), both with positive probability, and Y = 1[X = x₁]. Then H(Y | X) = 0, but H(Y | s(X)) > 0.
- The data-processing bound I(X̃; Y) ≤ I(X; Y) (Tishby Eq. (14), p. 9: "lossy compression cannot convey more information than the original data") guarantees the loss is never negative.
- **Consequence [POL]:** every compressed representation must keep an **expansion link** to its originals, and the compiler must be able to expand on demand. Multi-resolution representations are allowed; sufficiency for arbitrary future questions is never assumed.

**3.2 What is measurable and what is latent.**

| Measurable now | Latent (use only with explicit models) |
|---|---|
| tokens (input/cached/output), latency, $ | I(X; Y) for real tasks |
| task success on labelled tasks; exact-match for structured answers | world truth of unlabelled claims |
| evidence faithfulness: every answer sentence cites a supporting item (checkable for structured items) | calibrated truth probability of a specific claim |
| coverage of gold evidence items; validity-status accuracy against an oracle | "relevance" beyond a labelled set |
| abstention, split warranted / unwarranted (oracle) | |

**3.3 Probability, only with a stated model.**
- Prior 0.1 with likelihoods 0.9/0.1: one positive report gives 0.5; two *conditionally independent* positives give 0.9 (exact; `proofs/check_core.py`).
- If the second report is a copy of the first, the posterior stays **0.5**. With copy probability ρ = 0.5 it is 19/30 ≈ 0.633 [DER, checked].
- **Provenance is therefore a precondition of any Bayesian aggregation**: shared upstream sources must be known before likelihoods are multiplied.
- **Recommendation [POL]:** start with *typed* uncertainty: `none` (derived), `interval` (from a stated model), `estimate` (method + calibration set + error), `unknown`. Probabilistic-database semantics (possible worlds) are the upgrade path only if a workload needs query-time probability computation. Exact evaluation is hard in general (dichotomy results of Dalvi & Suciu [META]; Suciu et al. 2011 [META]).

**3.4 Metrics that avoid trivial abstention.** The primary metric is **correct, authorized, useful answers per total token-equivalent cost** (CUAT), where total cost includes ingestion, receipt writes, maintenance and validation.
- An abstention is charged the cost of its fallback (full recomputation or human escalation) and counts as a non-answer. **Abstaining on everything therefore scores CUAT = 0, never best** [POL].
- Report alongside: unsafe-serve rate (a served `valid` claim is false at the serve snapshot), unwarranted abstention, latency at p50/p95, and evidence faithfulness.

---

## 4. Cost-based decisions

**General per-request comparison [DER].**
- *Validate-then-serve:*

      E[C_V] = C_w/k + C_v + (1 − p)·C_r′ + ε_V·L

- *Recompute:*

      E[C_R] = C_r + ε_R·L

- Terms:
  - C_w/k: receipt-write cost amortized over k reuses.
  - C_v: validation cost.
  - p: probability the claim is still valid.
  - C_r′: recompute cost after a failed validation. It can be *below* C_r (replayed results reused) or *above* it (an extra round trip).
  - ε: unsafe-serve probability. It is 0 for Theorem-1 validators *conditional on their assumptions*, an estimate for empirical validators, and non-zero even for recomputation (C6, C9).
  - L: the loss from an incorrect serve.
- The constitution's inequality p > C_v / C_r is the special case C_w = 0, C_r′ = C_r, ε_V = ε_R.
- **General form, conditioned on pass/fail (AM16, Order 008).** With C_ret the claim-retrieval cost and C_maint/N the maintenance cost amortized over N reads:

      E[C_V] = C_ret + C_maint/N + C_v + p·α_pass·L + (1 − p)·(C_r|fail + α_fail·L)

  - α_pass: the probability that a served claim is wrong given that validation passed. It splits into a *freshness* error (stale inputs) and an *inference* error (wrong derivation). These are kept separate.
  - α_fail: the error of the recomputed answer after a failed validation.
  - **Only under a common conditional recompute cost and error** (C_r|fail = C_r, α_fail = α_R) and a common loss model does validation beat recompute iff:

      p·C_r > C_ret + C_maint/N + C_v + p·(α_pass − α_R)·L

  - This is algebra. It implies no measured gain. PF1–PF3 spending remains unapproved.
- **Guarantee vs estimate vs UX:** ε = 0 is a conditional *guarantee*; p, C_v and C_r are *statistical estimates* from logs [EMP]; the status labels are *UX*.

**WE1: arithmetic under prompt caching (hypothetical numbers; exact arithmetic checked).**
- The constitution example gives 2,200 against 10,000.
- If recomputation's 8,000-token stable evidence prefix is cache-read at 0.1×, recomputation costs about 2,800. Validation at 200 then gives 760 (73% saving).
- If the claim is an **absence over an unindexed region**, validation means a region scan costing 1,500. That gives 2,060 (26% saving).
- At p = 0.3 it gives 3,460 > 2,800: **recompute wins**. Break-even is p* = 15/28 ≈ 0.54.
- **Lesson:** the economics hinge on the access path for the scope query and on cache pricing, not on the existence of a receipt [consistent with RES-01 PA §6.2; E001a H2].

**WE2: constructive value beyond plain retrieval (privilege audit).**
- *Task:* an agent is asked several times a day, "Does anyone in department X have admin?". The derivation joins the directory, groups, role bindings and a role-implication table, and the agent explains the result: about 4,000 tokens, plus three queries.
- **Plain vector RAG** retrieves yesterday's chunk "no admins in X". After a hire it is **wrong**, with no signal that it is stale.
- **Plain SQL** is correct if the agent rewrites the four-way join correctly each time, at full derivation cost each time.
- **The store** keeps φ_c with Q_c = {the join's base-table predicate queries} and region tokens.
  - Unchanged tokens → serve `valid@σ` for about 4 token reads + an ACL check.
  - A changed token → replay → the new admin row appears as **counter-evidence**, with status `invalidated` and the row id.
  - No contract on the HR feed → the answer is **scoped**: "per directory@v812; HR hires not covered".
- Value: correctness against RAG, cost and latency against SQL re-derivation, and an explicit scope against both.
- **[EMP]:** whether real p and C_v make this cheaper than prompt-cached recomputation.

**WE3: counterexample where conventional tools win.**
- "How many incidents are open right now?" is one indexed SQL count plus formatting: C_r ≈ 150. Validation (token + ACL) costs about 100, and a receipt write about 20. The value churns (p ≈ 0.4).
- E[C_V] = 20 + 100 + 0.6·150 = **210 > 150**. **Just query.**
- Likewise, static-document QA: plain RAG suffices because nothing derived needs maintaining.

**WE4: value of information (validate before acting?).**
- Validate iff P(stale)·L ≥ C_v [EST concept: Howard 1966 [META]].
- With P(stale) = 0.02:
  - an incident action with L = 100,000 token-equivalents gives 2,000 ≥ 200 → validate;
  - a low-stakes digest with L = 1,000 gives 20 < 200 → serve labelled `unvalidated@σ`.
- *The validation policy should depend on the action's stakes, not only on the claim.*

---

## 5. Alternative foundations and decision record

| Criterion | (A) Deterministic evidence/claim/provenance store + context compiler | (B) Rich probabilistic knowledge model | (C) SQL + vector + versioned receipts/gateway | (D) Integrate existing systems only |
|---|---|---|---|---|
| Guarantees | Theorem 1 conditional; explicit kinds and status | Probabilistic semantics, only as good as the likelihood models | Same as A if A's logical model is adopted; none otherwise | Per component (IVM exact inside one database; lineage descriptive) |
| Complexity | Medium (logical model + validators) | High (inference, model elicitation) | Low–medium | Low per piece, high to integrate |
| Practical utility now | High for repeated operational questions | Low until models exist | High | Medium |
| Implementation risk | Medium (formalization rate [EMP]) | High | Low | Medium (no shared semantics) |
| Upgrade path | → B for `hypothesis` items; → engine only if bottlenecks are measured | — | → A's semantics as a library | → C/A |

**Decision record DR-01: accepted by Order 008 as a *provisional* PostgreSQL/gateway prototype basis, not a production or final product-form commitment.** Order 009 adds the sequencing:
- PF0: contract freeze;
- PF1: real-LLM interface pilot;
- PF2: minimal store;
- PF3: reuse economics;
- PF4: architecture.

Caching, tokens, pgvector and a custom engine are **not** prerequisites for PF1. pgvector is optional for retrieval and never a correctness primitive.
- **Choice:** adopt **A's logical model, implemented as C** ("A-on-C"):
  - the formal core of §2 is the contract;
  - PostgreSQL (with pgvector for recall) is the store;
  - receipts, claims and validation events are tables;
  - a gateway/library implements the validators and the context compiler;
  - existing IVM, CDC and lineage systems (D) serve as source adapters where present.
- **Rejected for now:** B (no likelihood models; typed uncertainty first). A custom engine (no measured need; constitution Art. VI).
- **The premise is narrowed, not failed:** "LLM-native knowledge *database*" becomes "LLM-native knowledge **contract and gateway** over existing databases".
- **Revisit when:** PF2/PF3 evidence shows (i) receipt/validation overhead dominates, (ii) cross-source consistent cuts are needed at scale, or (iii) probability queries are required by real tasks.
- **Rationale:** it is the simplest option that delivers R1–R3 and the conditional guarantee, and it is reversible.
