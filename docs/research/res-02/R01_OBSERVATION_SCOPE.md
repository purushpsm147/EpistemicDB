# RES-02/R01 — Observation-scope completeness and counter-evidence discovery

**Order:** Director Order 004 (issue #10) · **Role:** RES-02, research only · **Branch:** `research/res-02-r01` from `main` @ `ace8db6` · **Date:** 2026-12-02

**Status:** first research pass, for director review. This is not a protocol, a preregistration or an engineering decision. Nothing was executed.

**How to read this document.**
- Every statement is tagged:
  - **[EST]** an established result, with a cited source and location;
  - **[DER]** a proposition derived here (the proof sketch is given and is my own);
  - **[CONJ]** a conjecture;
  - **[SPEC]** speculation.
- Source read levels follow RES-01: **[FT]** full text read at the stated location; **[ABS]** abstract or official-doc snippet only; **[META]** bibliographic metadata only. The evidence ledger is in Appendix A.
- RES-01 (`docs/research/PRIOR_ART.md`, written PA §x) is **not repeated** here. This dossier adds one literature lineage that RES-01 did not cover, *database completeness reasoning*, and then attacks the two assumptions E001a takes as given: **A1** mediated gateway and **A2** complete declared domain (`E001A_PROTOCOL.md` §4.1).

---

## 0. Summary for the director

1. **The motivating example falls inside a decidable, well-studied fragment.** "No employee in department X has administrative privileges" is the negation of a Boolean conjunctive query q. It is *sound* to conclude it from observations exactly when the observations plus trusted completeness assertions entail *query completeness* of q. Razniewski & Nutt (PVLDB 2011) characterize that entailment and give its complexity: Theorem 6 on p. 753, Table 1 on p. 755 [EST, FT].
2. **Completeness cannot be derived from observations.** Under the open-world reading (the available data ⊆ the real world), no set of query answers proves that an absence claim is complete. Completeness must be *asserted* by someone with knowledge outside the data. Razniewski & Nutt say this directly (§7, pp. 755–756) [EST]; §4 P2 gives the formal version [DER]. **So any "sound" validator for absence or universal claims is sound *relative to trusted completeness assertions*, and its guarantee is only as strong as their authority.**
3. **Keeping the claim valid over time is a solved problem *inside* a mediated DBMS**: predicate locks, IVM, continuous queries, result-change notification, and E001a's range-version counters. It is **unsolvable without mediation**: a write that bypasses the change channel is indistinguishable from no write (P1) [DER from EST].
4. **Nondeterministic derivation (LLMs) changes what must be validated.** Exact replay checks that the *inputs* are unchanged. It does not check that the *inference* was entailed (CE7). Sound reuse needs a stored formal claim φ_c and a deterministic checker. For existential claims the certificate is a short witness. For absence claims it is a completeness assertion plus evaluation over the asserted region (P5) [DER]. The step from natural-language claim to φ_c is itself unverifiable (U2).
5. **Genuinely open, modestly:** (U1) obtaining completeness assertions from heterogeneous agent tool sources; (U2) faithful formalization of natural-language claims; (U3) a single receipt that integrates completeness, change capture, authorization and certificates, with cost measured against replay. **U1 and U2 are not data-system problems.** U3 is integration, not a new abstraction.
6. **Recommendation: NARROW** (§10). Drop "counter-evidence discovery" as a candidate native primitive: it is solved inside DBMSs and provably unsound outside them. Keep one cheap, deterministic hypothesis (H-R1: scope-weakened claims), deferred until E001 G04 results exist. Defer H-R2 (checker vs replay for LLM derivations), because it needs paid LLM calls.

---

## 1. Problem definition and formal terminology

### 1.1 Objects
- **Ideal state** D̂_t: the real-world facts at time t. **Available state** Ď_t ⊆ D̂_t: what the sources actually hold. This is the *partial database* (D̂, Ď) of Razniewski & Nutt, §3.2, p. 750 [EST, FT]. E001a has **no** ideal/available split: its world state is the full state (§4.1, "f, O and D(c) are defined over the full world state").
- **Visible state** V_{p,t} ⊆ Ď_t: what principal p can read at t, after row- or partition-level authorization.
- **Claim** c = (φ_c, t_c, p_c): a sentence φ_c of a formal query language L, asserted at t_c by principal p_c. A *value* claim is the Boolean sentence "q_c = v".
- **Derivation** f: a (possibly stochastic) procedure that issues observations O = {o_i = (q_i, source, t_i, r_i, κ_i)}. Here κ_i is a **completeness annotation** with three values: `complete`, `truncated` (pagination or cap), or `filtered` (authorization).
- **Completeness assertions** C_t: a set of table-completeness statements Compl(R(s̄); G) [Razniewski & Nutt §3.3, p. 751, EST]. Each says that every ideal R-tuple satisfying condition G is present in the available state. Each assertion carries an **authority** (who asserts it) and a **validity interval**.

### 1.2 Four distinct completeness notions (the literature and E001 use only some of them)

| Notion | Question | Observable from data? | Prior art | In E001a? |
|---|---|---|---|---|
| **K1 Source completeness** | Does Ď hold every relevant real-world fact? | **No** (P2) | Motro 1989; Levy 1996; Razniewski & Nutt 2011; Fan & Geerts 2010 | **No**: the world is assumed to be the source |
| **K2 Observation completeness** | Did the agent read *all* of the source's relevant region (pagination, caps, authorization filtering)? | Only if the access interface reports it | RES-01 PA §5.3 (open); E001a D1 | Yes for truncation (D1); **no** for authorization-filtered reads |
| **K3 Temporal coverage** | Has anything in the region changed since the observation? | Only under mediation (A1) | Predicate locks, OCC/SSI, IVM, continuous queries, CQN | Yes, via RVC under A1/A3 |
| **K4 Semantic scope** | Is φ_c the right formalization of the claim? Does its region include every relation that can make it false (role inheritance, groups, rule tables)? | **No** | Specification problem; no data-system solution | Partly: latent L3 (one omitted sub-range) |

**Support region** (justified scope) of c at t: the intensional region Reg(φ_c), meaning the selection conditions over relations whose content can change φ_c's truth. For an absence claim it covers *possible* tuples, not only stored ones, so it is described by a predicate (as in a predicate lock or a TC condition), never by a list of record IDs. This refines RES-01 PA §5.1 "justified scope" and E001a's D(c).

**Counter-evidence for c**: a fact whose presence or absence makes ¬φ_c true. *Counter-evidence discovery* is the search for a witness of ¬φ_c inside Reg(φ_c).

**Validator** V: a decision procedure run at reuse time (t′, p′) with output serve / recompute / abstain / deny. V is **sound under assumptions A** if V = serve ⇒ D̂_{t′} ⊨ φ_c and p′ is authorized for Reg(φ_c), for every state satisfying A.

---

## 2. Prior-art comparison: what each line of work actually solves

This section covers only what RES-01 did not, plus the role each line plays for observation scope specifically. RES-01's agent-memory papers are not re-reviewed.

| Line of work | What it solves for scope completeness | What it assumes | What it does *not* solve | Sources |
|---|---|---|---|---|
| **Completeness reasoning** (TC/QC statements) | Decides whether completeness assertions entail completeness of a query answer. For CQs: C ⊨ Compl(Q) iff Q ⊆ Q^C (Thm 6, p. 753). Complexity ranges from polynomial (linear relational) to Π₂ᴾ-complete (CQ with comparisons) (Table 1, p. 755). Instance-aware reasoning has polynomial data complexity (Thm 14, p. 754). Aggregates: count/sum reduce to TC-TC entailment (§5.3). | The TC statements are **given and trusted** | Where the statements come from. In the authors' words: "given completeness statements cannot be verified. They can only be given on basis of information that is outside the available database" (§7, p. 755–756) | Razniewski & Nutt 2011 [FT]; Motro 1989 [META]; Levy 1996 [META; content via R&N p. 750]; Fan & Geerts 2010 [META]; Razniewski et al. SIGMOD 2015 (extent of completeness of answers) [META]; Darari et al. ISWC 2013 (RDF completeness statements) [META] |
| **Completeness with negation** | Levy reduced TC-QC to *queries independent of updates*, but "this reduction introduces negation, and thus, except for trivial cases, generates QIU instances for which no decision procedures are known" (R&N p. 750) | — | A general decision procedure once queries contain negation beyond the top-level negation of an absence claim | R&N p. 750 [FT]; Elkan 1990 [META]; Levy & Sagiv 1993 [META, via RES-01] |
| **Incomplete information / CWA** | Certain-answer semantics over incomplete databases. The closed-world assumption *postulates* completeness. | CWA: the database is complete by fiat | It assumes K1 instead of establishing it | Reiter 1978 [META]; Imieliński & Lipski 1984 [META] |
| **Predicate locks / phantoms** | K3 for predicate regions inside one DBMS transaction | Every write is mediated by the lock manager | K1, K2, K4; cross-source; long-lived reuse (locks are short-lived) | Eswaran et al. 1976 [META]; Jordan et al. 1981 "Precision locks" [META] |
| **IVM / continuous queries / CQN / percolators** | K3 with materiality (result-change rather than object-change) for supported query classes | Writes are captured by the engine or by change data capture | K1, K4; unmediated sources | RES-01 PA §4 (DBSP, Noria, Oracle QRCN, Elasticsearch percolate) |
| **Truth maintenance** | Retracts beliefs whose justifications fail. Doyle's non-monotonic justifications can condition on nodes being OUT. | The set of nodes is closed: a new fact matters only once it is asserted *and linked* | Discovery: a newly created employee is not a node until something asserts it, so the TMS turns the problem into dependency capture | Doyle 1979 [META; characterization from secondary knowledge, location not verified]; de Kleer 1986 [META] |
| **Provenance** | Positive provenance (semirings) explains *present* answers. Why-not provenance explains *missing* answers. First-order provenance with negation needs "dual indeterminates" for negative facts. | A closed database instance | Absence claims need provenance over *absent* tuples, i.e. over the region rather than over records. Semiring provenance alone does not provide that. | Green et al. 2007 (via RES-01); Grädel & Tannen arXiv:1712.01980 [ABS]; Chapman & Jagadish SIGMOD 2009 [META]; Herschel & Hernández PVLDB 2010 [META] |
| **Exact replay / semantic caching** | K3 by re-observation; result equality implies unchanged inputs | Replay can reach the same sources with the same completeness | K1, and K2 if the replay is truncated in the same way. Replay of a nondeterministic f is not reproducible: up to 15% accuracy variation across runs in "deterministic" settings (Atil et al., arXiv:2408.04667 abstract) | RES-01 PA §6.3; Atil et al. [ABS] |
| **Certifying algorithms** | Output plus a certificate that a simple checker verifies: separates untrusted generation from trusted checking | A checker exists for the property | Which properties have *short* certificates | McConnell et al. 2011 [META] |
| **Domain closed-world reasoners** | E.g. SMT reasoning over the complete set of cloud access policies: the *exact* "who has admin" question, for one provider's policy language | The policy set is the complete ground truth (K1 holds by construction) | Anything outside the provider's policy universe | Backes et al. FMCAD 2018 (Zelkova) [META only: full text not reachable from this environment] |
| **Row-level security** | — | — | Under PostgreSQL RLS, rows hidden by a policy "are silently suppressed; no error is reported". The diagnostic setting `row_security = off` makes such queries raise an error instead. This is a K2 failure mode with an available detection switch. | PostgreSQL 18 docs, CREATE POLICY / ddl-rowsecurity [ABS: search-snippet quotes; postgresql.org not reachable] |

**Agent-memory work since RES-01.** Targeted arXiv API searches on 2026-12-02 ("closed world"+agent, completeness+absence+agent, "query completeness", phantom+agent+memory, counter-evidence+agent+memory) found **no** agent-memory paper using TC/QC completeness reasoning. Two adjacent items:
- *Closed-World Resolution Against Tool Hallucination* (arXiv:2609.19425) uses closed-world registry membership for tool names, not data completeness [ABS].
- *Continuity Kernel* (arXiv:2608.11632) revalidates changes against "an exact predecessor head or typed absence" at activation [ABS]. This is a K3 mechanism (typed absence of a key), not K1.

**This is absence of evidence from a limited search**, not proof of a gap.

---

## 3. Minimal counterexamples and correctness boundaries

Running claim: φ = ¬∃e. Emp(e, X) ∧ Admin(e), derived at t₀ by agent principal p₀.

| ID | Scenario (minimal) | What breaks | Detectable? | Who already handles it |
|---|---|---|---|---|
| **CE1** Phantom insert | At t₁ > t₀, e₉ is inserted with Emp(e₉, X) ∧ Admin(e₉). Every record in O is unchanged. | A validator that re-reads only O (record-extensional) serves φ, which is now false | Yes, **if** writes to Reg(φ) are mediated | Predicate locks, CQN/IVM, E001a RVC (T5/T6) |
| **CE2** Truncated observation | `list_employees(dept=X)` returns 100 rows and a `next` token. The agent reads page 1 only. | φ was never justified (K2) | Only if the interface exposes the token or a count. Undetectable for silent caps. | E001a D1 (flagged truncation); silent caps are unaddressed |
| **CE3** Source incompleteness | HR has hired e₉ and the identity provider granted admin, but the directory that the agent queries has not synced yet. Ď ⊭ ¬φ is not the issue: Ď ⊨ φ while D̂ ⊭ φ. | No query over the available state can detect it (P2) | **No**, without an external completeness assertion | Completeness reasoning, *given* TC statements; nothing derives them |
| **CE4** Semantic scope (K4) | Admin is granted indirectly, through group G ∈ Groups(e) with Role(G, admin), or a new role "Owner" is added that implies admin. No tuple of Emp or Admin changes. | Reg(φ) was mis-specified: it omits Groups, Role and the role-implication rules | No: the validator faithfully checks the wrong predicate | Domain closed-world reasoners (Zelkova-style) inside one policy universe; otherwise unsolved |
| **CE5** Authorization-filtered derivation | p₀ cannot read the contractor partition of X; RLS silently returns the visible subset. Contractor e₉ is admin. | φ is derived over V_{p₀}, not Ď (K2 failure disguised as complete) | Yes, if the access path reports filtering (PostgreSQL `row_security = off` errors on filtering); otherwise no | E001a sidesteps it: D(c) is over the full state and requests are denied when R(K) is unreadable |
| **CE6** Validator as inference channel | Low-privilege p′ asks "does φ still hold?". The validator re-checks with system privileges and answers "yes". | Leaks one bit about rows p′ may not see, per query | n/a (a policy question) | E001a serve rule (deny unless all of R(K) is readable). MAP-Graph/MemTX scope intersection, conditional on declared provenance (PA §5.5) |
| **CE7** Nondeterministic inference | An LLM reads a correct 300-row export and outputs φ, overlooking row 212 (Admin = true). Exact replay of the *query* returns identical bytes. | Input validity ≠ inference validity: replay certifies a claim that was never entailed | Only by a checker that evaluates φ over the observations, or by redundant re-inference (empirical) | Certifying-algorithm pattern; LLM self-consistency (S2/S3 only) |
| **CE8** Time-of-check to time-of-use | Validation at t_v passes; admin is granted at t_v + ε; the agent acts at t_v + 2ε | No validator can close this without a source-side fence or lock | — | E001a fence (§4.3) shrinks the window. Closing it needs source transactions (PA §5.4) |
| **CE9** Revocation | p₀'s claim is reused by p₁ after p₁ loses access to the contractor partition. φ is still true. | Truth is unchanged but servability changed. Truth and authorization are separate axes. | Yes, with a versioned ACL in the fence | E001a P12 |

**Correctness boundary [DER].** CE1, CE2 (flagged) and CE5 (with reporting), CE6, CE8 (window only) and CE9 are handled by existing mechanisms *when sources are mediated and report completeness*. **CE3, CE4 and CE7 are not handled by any data-system mechanism.** CE3 needs authority (P2). CE4 needs correct specification. CE7 needs a certificate over a formal claim.

---

## 4. Candidate models and propositions

**P1 (Indistinguishability) [DER; folklore, cf. Tether Observation 1 via PA §2.1 and phantoms in Eswaran et al.].**
Let V decide using only information I (the receipt plus the answers to the queries V issues). If there are states s, s′ that agree on I but disagree on φ_c, then V is unsound on one of them.
- *Corollary 1a.* A record-extensional validator (one that reads only the records in O) is unsound for every claim that is not preserved under insertions outside O. Absence and universal claims are such claims.
- *Corollary 1b.* For claims preserved under insertion (existential positive / UCQ), re-checking one stored witness is sound for *true* (cf. E001a T2-true).
- *Proof sketch:* insert a tuple satisfying Reg(φ_c) outside O.

**P2 (Completeness is not observable) [DER; stated informally in R&N §7, pp. 755–756].**
Under the open-world partial-database semantics, for any available Ď and any query q with a satisfiable region, there is an ideal D̂ ⊇ Ď with q(D̂) ≠ q(Ď). So no set of observations of Ď entails Compl(q).
- *Proof sketch:* add to D̂ a fresh tuple satisfying q's body, which is possible when the domain is not exhausted.
- *Consequence:* a sound validator for absence claims must take some completeness assertion C as a **trusted input**. Its guarantee is "φ_c holds **if C holds**". Recording *who* asserted C, and when, is the only thing a system can add.
- *Exception:* closed domains where the source *is* the ground truth (an IAM policy store, a ledger of record). There K1 holds by construction. This exception is common in practice and important.

**P3 (Static scope sufficiency is decidable for the core fragment) [EST: R&N Thm 6 p. 753, Table 1 p. 755, Thm 14 p. 754].**
An absence claim φ = ¬∃x̄. B(x̄) is justified by observations **if** the Boolean CQ q = ∃x̄. B(x̄) evaluates to false over Ď and C ⊨ Compl(q). Within TC-based justification the converse also holds, by Thm 6; it is not claimed for other sources of justification. For the running example, sufficient TC statements are:

    Compl(Emp(e, d); d = X)   and   Compl(Admin(e); Emp(e, X))

Deciding the entailment ranges from PTIME (linear relational TC statements and queries) to Π₂ᴾ-complete (CQs with comparisons), and has polynomial data complexity when the instance is taken into account.
- **Implication:** the "did we capture everything?" question is *computationally cheap* for small agent claims. Its difficulty is **epistemic** (P2), not computational. This contradicts any framing that presents scope completeness as a hard algorithmic gap.
- *Caveat:* with negation inside B, no general procedure is known (R&N p. 750). For full first-order φ, entailment is undecidable [DER: reduce finite validity, Trakhtenbrot's theorem; textbook location not verified in this pass].

**P4 (Temporal maintenance needs mediation or independence) [DER from EST].**
For a claim justified at t₀, serving at t′ is sound iff (a) C still holds over [t₀, t′] (completeness assertions are time-indexed) and (b) either no write touched Reg(φ_c) in (t₀, t′], established through a mediated version or notification channel (K3), or each write is provably irrelevant (Blakeley et al.; Elkan; Levy & Sagiv; via PA §4).
- Without (b), P1 applies to time.
- Without (a), CE3 applies even when (b) holds: the source itself lags.

**P5 (Certificate asymmetry for nondeterministic derivations) [DER; pattern from McConnell et al. 2011].**
Suppose f is stochastic. Sound reuse is possible iff c is stored with a formal φ_c and a deterministic checker Chk such that Chk(O, C) = accept ⇒ φ_c holds under the assumptions. Then:
- **Existential φ:** the certificate is a witness. Checking costs O(|witness|), and it re-checks cheaply at reuse (P1, Corollary 1b).
- **Absence or universal φ:** the certificate is (C, evaluation of q over the region C covers). Its cost scales with the region unless an index, aggregate or counter exists. This is consistent with E001a's H2 (cost depends on access path, not on monotonicity).
- **Re-running f is neither necessary** (given Chk) **nor sufficient** (non-reproducible; CE7).
- *Limit:* soundness is relative to φ_c. The natural-language → φ_c step is not covered (U2, CE4).

**P6 (Authorization) [DER].**
- (a) If Reg(φ_c) ⊄ V_{p′}, then answering p′ with a validity verdict discloses information about Reg(φ_c) \ V_{p′}. Non-leaking soundness therefore forces **deny** (this is E001a's rule).
- (b) A derivation over V_{p₀} supports φ_c over Ď only if the observation is annotated `filtered` = false. Absence of rows under silent filtering is not evidence of absence (CE5).
- (c) Revocation changes V, not D̂, so validity and servability must be checked separately (CE9).

**Synthesis: the soundness contract.** A validator may **serve** an absence or universal claim only if every condition below holds:

| Condition | Meaning |
|---|---|
| F | φ_c is formal and lies in a decidable fragment |
| C | trusted, time-valid TC statements entail Compl(q_c) (P2, P3) |
| O | every observation is annotated `complete` (not `truncated` or `filtered`) |
| M | writes to Reg(φ_c) are mediated, or proved irrelevant (P4) |
| K | a deterministic checker accepted φ_c over O (P5) |
| A | Reg(φ_c) ⊆ V_{p′}, checked inside a versioned fence |
| T | the expiry and fence conditions hold (E001a §4.3) |

- **If C is missing:** do not abstain silently. **Weaken** the claim to its certified scope, e.g. "no employee of X *in directory D as of t₀, all pages read*, has admin". Computing the complete part of an answer is itself prior art (Razniewski et al. SIGMOD 2015, title-level [META]).
- **If F, O, M or K is missing:** recompute (when the recompute can satisfy them) or abstain.
- **If A is missing:** deny.

---

## 5. What is genuinely unresolved

| ID | Open problem | Is it a data-system problem? | Strength of the gap |
|---|---|---|---|
| U1 | **Sourcing completeness assertions** from heterogeneous agent tool sources (SaaS APIs, directories, web), with authority and validity intervals. No standard interface publishes them. R&N §7 lists only external bases: domain knowledge, process deadlines, known cardinalities. | Mostly **no**: a protocol/ecosystem problem | Real but outside our core. It is the true bottleneck for sound absence claims. |
| U2 | **Faithful formalization** of natural-language claims into φ_c, including complete regions (K4) | **No**: semantic parsing; empirical at best | Real. Bounds every guarantee. |
| U3 | **Integrated receipts**: completeness annotations + TC assertions + region versions + principal + certificate in one reuse record, with cost against exact replay | **Partly**: integration and gateway | Unexplored in what I found (§2), but each component exists. Novelty is modest. |
| U4 | **Economics** of TC-QC checking plus region versioning against replay under prompt caching | Empirical | Partly addressed by E001 (versioning under assumed K1). Not addressed for K1/K2. |

**Not unresolved** (do not claim novelty):
- phantom detection and result-change notification inside a DBMS;
- TC-QC reasoning for CQs, including aggregates (count/sum);
- dependency-directed retraction;
- the certificate pattern;
- deny-on-unreadable-scope authorization.

---

## 6. Follow-on hypotheses (two at most)

### H-R1: Scope weakening beats both abstention and unscoped serving (deterministic, cheap)

**Statement.** In simulated worlds with ideal/available divergence (K1 gaps, at sync lag λ) and K2 gaps (truncation, silent filtering), a policy that serves each absence or universal claim **weakened to its certified scope** reaches:
- an unsafe-serve rate whose one-sided 95% upper bound is ≤ ε, where unscoped serving exceeds ε; **and**
- a decision-sufficient answer rate at least δ above abstain-on-uncertified.

Unsafe serve here means the served claim is false in D̂. A weakened claim counts as safe if it is true as stated.

**Baselines (strong).**
- B-replay: exact query replay, then serve the unscoped claim.
- B-abstain: abstain on every uncertified absence claim.
- B-TTL.
- B-oracle-C: perfect completeness knowledge, as an upper bound.
- Optional S3 pre-filter: an "is this complete?" self-check.

**Metrics.**
- Unsafe-serve rate, with an exact Clopper–Pearson bound.
- Decision sufficiency: the downstream task outcome under the weakened claim equals the outcome under the true unscoped claim, with a deterministic task oracle.
- Cost per correct authorized answer (E001a §8.5 ledger).

**Disconfirmation.** H-R1 is false if either of these holds:
- (i) in the majority of cells, weakened claims are decision-insufficient at a rate within δ of abstention (weakening collapses to abstention); or
- (ii) B-replay with K2 flags alone achieves the same unsafe bound. That would mean K1 gaps are not the binding failure in realistic parameter ranges.

**Pre-commitment:** if (i) holds, recommend that absence claims without authoritative completeness are simply not served.

**Feasibility.**
- Extends the E001a generator: split world state into D̂/Ď with a sync-lag process and an RLS filter. No LLM is needed.
- Order of magnitude: 1–3 engineering days on the existing harness; ≤ 2 CPU-h; 0 GB beyond E001 scale; $0.
- **Should only start after E001 G04**, so ENG-01's harness and budget are not contended.

### H-R2: Checkers, not replay, catch nondeterministic inference errors (needs a paid LLM: deferred)

**Statement.** For agent claims expressible in the F fragment, a deterministic checker over the recorded observations rejects ≥ 90% of claims that were false at derivation time (inference errors, CE7). Exact query replay (input equality) rejects ≈ 0% of them. The checker's added cost is ≤ the cost of one re-derivation.

**Baselines.**
- Exact replay.
- Self-consistency (k re-derivations, majority vote).
- LLM claim-check in the style of 2609.25130 (PA §3).

**Disconfirmation.** H-R2 is false if either of these holds:
- (i) the NL → φ_c formalization error rate is ≥ the inference error rate it removes, i.e. the checker only relocates errors (measured against hand-labelled φ_c on a held-out set); or
- (ii) the checker's cost exceeds re-derivation in the majority of claim classes.

**Feasibility.**
- Needs real LLM derivations. Order of magnitude: 500 claims × 5 runs × ~3k tokens ≈ 7.5M tokens.
- **This requires owner spending approval**, which is not requested here.

---

## 7. Strongest argument against building EpistemicDB on this axis

1. **Where soundness is achievable, it is already built.** If the claim is a formal query over a mediated store with authoritative completeness, then predicate locks, IVM, result-change notification and catalog metadata answer "is it still true?" exactly. For the motivating privilege question, closed-world policy reasoners exist inside cloud providers.
2. **Where it is not achievable, nothing can be built.** P1 and P2 make unmediated or open-world absence claims *unsound for any system*. A new database does not create the missing completeness assertions (U1) or the missing formalization (U2).
3. **What remains is thin.** It is a receipt format plus a gateway that annotates completeness and weakens claims. That is a library or protocol, not a storage engine. RES-01's economic evidence (re-reading is often cheapest, PA §6.2) further limits the value of anything that adds per-claim state.

**Counter-consideration (weak).** Agents routinely make absence claims over sources that do *not* meet the contract, and today nothing labels them. A cheap, honest scoping layer could have safety value even if it saves no cost. This is a product hypothesis, not a research finding [SPEC].

---

## 8. Overlap with E001 and justification for independent work

| E001a element | Relation to R01 |
|---|---|
| A1 mediated gateway; A3 RVC semantics | **Assumed** by E001a; R01 shows they are *necessary* (P1, P4). No duplication. |
| A2 complete declared domain; L3 latent sub-range omission | E001a treats a K4 gap as *injected noise*. R01 treats K1 and K4 as *unobservable by construction* (P2) and asks what can be served instead. |
| D1 truncation (K2) | Covered by E001a. R01 adds **authorization-filtered** observations (CE5), which E001a avoids by defining D(c) over the full state. |
| Requester-independent D(c), deny rule, fence, revocation (P12) | Same as P6. **No new work needed.** |
| Deterministic f (E001a §14) | R01's P5/H-R2 address the excluded LLM case. |
| T3-false abstention under the unfenceable API | An instance of P2/P4: an absence over an unversioned, unmediated source. R01 generalizes why abstention (or weakening) is forced. |

**Justification:** H-R1 tests the K1/K2 regime that E001a excludes by design. H-R2 tests the nondeterministic regime that E001a excludes explicitly. **Neither should run before E001 G04.** If E001 H1 fails economically, H-R1 keeps safety-only value; H-R2 does not depend on it.

---

## 9. Feasibility and resource summary

| Item | Cost | Gate |
|---|---|---|
| This dossier | Research only; one session | Order 004 |
| H-R1 simulation | ~1–3 engineering days; ≤ 2 CPU-h; $0 | Director order after E001 G04 |
| H-R2 LLM study | ~7.5M tokens (order of magnitude); hand-labelled φ_c set | Owner spend approval and director order |
| Additional reading (Appendix B) | ≤ 1 session | Optional |

---

## 10. Recommendation: **NARROW**

1. **Stop** pursuing "counter-evidence discovery" and "the system knows it has captured everything" as candidate native primitives. The first is solved in mediated stores. The second is impossible without external assertions (P2).
2. **Narrow** the R01 line to the soundness contract (§4) and scope weakening. Treat it as a *gateway/library* question, and evaluate it only through H-R1 after E001 G04.
3. **Defer** H-R2 until spending is approved and E001 has reported.
4. **Backlog:** U1 as a protocol topic (completeness assertions from tool sources), outside the database question.

---

## Appendix A. Evidence ledger (read levels; access 2026-12-02)

| Source | Metadata verified via | Read level and locations |
|---|---|---|
| Razniewski & Nutt, "Completeness of Queries over Incomplete Databases", PVLDB 4(11):749–760, 2011, doi:10.14778/3402707.3402715 | Crossref; PDF from vldb.org/pvldb/vol4/p749-razniewski.pdf | **[FT]** §1 (p. 750 related work, incl. Levy/QIU), §3.2–3.3 (pp. 750–751), Thm 6 (p. 753), Thm 9 (p. 753), Thm 14 (p. 754), Table 1 (p. 755), §7 (pp. 755–756). Page numbers come from the printed footers; no section was read in full. |
| Motro, "Integrity = Validity + Completeness", ACM TODS 14(4):480–502, 1989, doi:10.1145/76902.76904 | Crossref | [META] (abstract via search snippet) |
| Levy, "Obtaining Complete Answers from Incomplete Databases", VLDB 1996, pp. 402–412 | VLDB/DBLP page (search) | [META]. PDF returned 403. Content cited only as reported by R&N p. 750. |
| Fan & Geerts, "Relative Information Completeness", ACM TODS 35(4):27, 2010, doi:10.1145/1862919.1862924 (PODS 2009, pp. 97–106) | Crossref; researchr | [META] |
| Razniewski, Korn, Nutt, Srivastava, "Identifying the Extent of Completeness of Query Answers over Partially Complete Databases", SIGMOD 2015, pp. 561–576, doi:10.1145/2723372.2750544 | Crossref | [META] |
| Darari, Nutt, Pirrò, Razniewski, "Completeness Statements about RDF Data Sources and Their Use for Query Answering", ISWC 2013, LNCS, pp. 66–83, doi:10.1007/978-3-642-41335-3_5 | Crossref | [META] |
| Reiter, "On Closed World Data Bases", in *Logic and Data Bases*, 1978, pp. 55–76, doi:10.1007/978-1-4684-3384-5_3 | Crossref | [META] |
| Imieliński & Lipski, "Incomplete Information in Relational Databases", JACM 31(4):761–791, 1984, doi:10.1145/1634.1886 | Crossref | [META] |
| Jordan, Banerjee, Batman, "Precision Locks", SIGMOD 1981, doi:10.1145/582338.582340 | Crossref | [META] |
| Eswaran et al., CACM 19(11):624–633, 1976 | RES-01; Crossref also lists a 1989 reprint (doi:10.1016/b978-0-934613-53-8.50039-x) | [META] |
| Elkan, PODS 1990, pp. 154–160, doi:10.1145/298514.298557 | Crossref | [META] |
| Doyle, AI 12(3):231–272, 1979, doi:10.1016/0004-3702(79)90008-0 | Crossref | [META] |
| Chapman & Jagadish, "Why Not?", SIGMOD 2009, pp. 523–534, doi:10.1145/1559845.1559901 | Crossref | [META] |
| Herschel & Hernández, "Explaining Missing Answers to SPJUA Queries", PVLDB 3(1–2):185–196, 2010, doi:10.14778/1920841.1920869 | Crossref | [META] |
| Grädel & Tannen, "Semiring Provenance for First-Order Model Checking", arXiv:1712.01980v1 | arXiv API | [ABS] |
| McConnell, Mehlhorn, Näher, Schweitzer, "Certifying Algorithms", Computer Science Review 5(2):119–161, 2011, doi:10.1016/j.cosrev.2010.09.009 | Crossref | [META] |
| Backes et al., "Semantic-based Automated Reasoning for AWS Access Policies using SMT", FMCAD 2018, pp. 1–9, doi:10.23919/fmcad.2018.8602994 | Crossref | [META]. Full text not reachable. |
| Atil et al., "Non-Determinism of 'Deterministic' LLM Settings", arXiv:2408.04667v5 | arXiv API | [ABS] |
| arXiv:2609.19425v1 (Closed-World Resolution…); arXiv:2608.11632v1 (Continuity Kernel) | arXiv API | [ABS] |
| PostgreSQL 18 docs, CREATE POLICY / ddl-rowsecurity | Web search snippets | [ABS]. postgresql.org was not reachable; quotes come from search results and should be re-checked. |

## Appendix B. Not verified / limitations of this pass
- Levy 1996 full text (403), Zelkova full text, PostgreSQL docs page and Doyle's full text were not read. Statements relying on them are labelled.
- The textbook location of Trakhtenbrot's theorem (used for the first-order undecidability remark in P3) was not verified.
- Razniewski–Nutt complexity results were read from the theorem statements and Table 1. Proofs (appendices) were not checked.
- The agent-memory novelty search was six arXiv API queries. It was not a systematic review.
- Propositions P1, P2 and P4–P6 are short derivations by the author and have not been peer reviewed. They should be read as definitions that make the boundaries precise, not as new theory.
