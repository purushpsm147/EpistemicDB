# FOUND-01 Part II — Validator soundness, claim graphs, authorization closure

**Owner-requested continuation** (2026-12-04) of `FOUNDATION.md` §2. Same tags apply: [EST], [DER], [EMP], [POL].

Theorem 1 says reuse is correct *if* the scope answers are unchanged (A5). Part II asks **when each cheap validator actually establishes A5**, how validity composes across derived-of-derived claims, and how authorization composes. Toy instances are machine-checked in `proofs/check_extensions.py` (9/9 PASS).

---

## 1. Regions, locality and region tokens

**Definition II.1 (Region; restriction).** A region R of relation Rel is a tuple predicate θ_R. For a state D, D|_R = {t ∈ D.Rel : θ_R(t)}. Restriction to a family of regions is componentwise.

**Definition II.2 (Locality).** A query q is *local to* a region family ℛ iff ∀D, D′: D|_ℛ = D′|_ℛ ⇒ q(D) = q(D′).
- Selections σ_θ(Rel) and the Boolean ∃t ∈ Rel. θ(t) are local to {θ}.
- A select-project-join query over base relations R₁ … R_n with selection predicates θ₁ … θ_n is local to {θ₁ … θ_n}. This is conservative: the truly relevant part of R₂ depends on R₁'s content (a semi-join), so the static region over-approximates it, which is sound [DER].

**Definition II.3 (Region token semantics T).** A token τ_R is a counter maintained by the source such that, for every single write w taking D to D′:
- τ_R never decreases;
- τ_R increments whenever **the old version or the new version of the written tuple satisfies θ_R and the tuple changed**.

This is E001a's range-version-counter rule (E001a §3.5, items 1–4: inserts, deletes, updates, and moves between keys bump both the old and the new key).

**Lemma L1 (token soundness) [DER; single-write step machine-checked, X2: unsat].** If τ_R(σ) = τ_R(σ′) and T held for every write between σ and σ′ (no lost increments), then D@σ|_R = D@σ′|_R.
- *Proof:* by induction over the writes. A write that does not bump the token touches no tuple whose old or new version lies in R, so D|_R is unchanged.

**Corollary.** If every scope query of c is local to regions with sound tokens, unchanged tokens establish A5.

**Token obligations (Order 008, correction 2).** L1 holds only when every item below holds. These are **PF2 requirements, binding before tokens are implemented**. Tokens are optional for PF2 and are *not* PF0/PF1 blockers.
- **Transactional.** Each bump happens in the same transaction as its write, so a rollback also rolls back the bump. Readers read the token and the data in the same snapshot transaction.
- **Monotone and never reused.** Every source restore, reset, wrap-around or reinitialization starts a new token *epoch*, and an epoch change invalidates every claim.
- **All relevant writes covered.** Moves (old and new region, L1a), bulk loads, `TRUNCATE`, DDL and any write path that bypasses the triggers are either rejected or force an epoch change.
- **Optimistic invalidators only.** A token proves neither source completeness (K-world) nor replica catch-up (K-ingest).
- **HTTP ETags are not inherently snapshots.** Cross-source consistent cuts over independent REST or document sources are not assumed (other adapters optional later, as separate scoped observations).

**Counterexample L1a [X1: sat].** A token that bumps only on inserts and deletes misses an update that *moves* a tuple into R (dept Y → X with admin = true). The region changed, but the token did not. This is why "old **or** new version" is required.

**Counterexample L1b (C7).** A lost increment (a change-feed gap) violates T. Mitigation: contiguous sequence numbers plus a check that the last applied sequence number equals the source head. A gap or an unreadable head gives `unverifiable`.

**Lemma L2 (coarsening) [DER; X3: unsat].** If θ_R ⇒ θ_R′ (R ⊆ R′), then D|_R′ = D′|_R′ implies D|_R = D′|_R.
- So tokens may be kept per **partition key** (e.g. per department), a coarser region than the claim's predicate. This is sound, but it causes **false invalidations**: the token changes while D|_R does not.
- The false-invalidation rate lowers the effective p in the cost model (`FOUNDATION` §4, WE1) [EMP].

## 2. Witness and materiality validators

**Lemma L3 (witness) [DER].** Let g(D) = ∃t̄. θ(t̄), where t̄ may span several relations (a join witness). If every component of a stored witness w̄ is re-read at σ′, is present, and satisfies θ under the **same rule version**, then g(D@σ′) = true.
- It validates *true* only, never *false*.
- It establishes **equality of the claim value**, not A5 equality of observations (Order 008). The same holds for materiality certificates.
- Its cost includes one access per witness component plus evaluation of θ. This follows the Order 007 P5 qualification.

**Definition II.4 (Materiality certificate).** M is a certificate for g on 𝒟 iff ∀D, D′ ∈ 𝒟: M(D, D′) ⇒ g(D) = g(D′). This is the irrelevant-update notion (Blakeley et al.; Elkan; Levy & Sagiv, via RES-01 [META]).

**Proposition II.1 (corrected per Order 008: deltas are sufficient, not necessary) [DER].** A token reveals only *that* the region changed. To check a non-trivial M(D, D′), the validator needs *some* evidence about the content of the change. A gap-free before/after delta feed is **one sufficient source capability**.
- Source-provided certificates, declared invariants, or direct queries against the current state can also suffice. Example: re-read the current minimum with an indexed probe.
- *Example (minimum price, ties broken by id):* "only prices of non-minimal eligible rows increased, and no eligible row was inserted or deleted" is a sound certificate. Checking it from a token alone is impossible; a delta, or a direct indexed re-read, suffices.
- **Consequence:** materiality-aware validation depends on what a source can expose. No materiality-certificate engine is planned for v1 (AM6, nonblocking).

## 3. Source capability hierarchy (what each source regime permits)

| Source capability | What it exposes | Sound validators available | Absence claims (newly matching records) |
|---|---|---|---|
| `current`-only reads | state at read time | single atomic predicate query replay; recompute | only via a single atomic, complete predicate query per serve; multi-call cannot be fenced (E001a §4.3a) |
| region token (T) | τ_R per region | token (L1, L2; all token obligations in §1), replay | yes, if T includes moves (L1a); tokens are optimistic invalidators |
| snapshot / version reads | D@v | replay at a version; consistent multi-query cuts *within that source* | yes |
| gap-free delta feed | before/after images with sequence numbers | materiality (II.1: one sufficient capability, not the only one), incremental maintenance (IVM) | yes |
| completeness contract | D|_R = W|_R (asserted) | world-scope claims | world-level absence (contract-relative) |

**Design rule [POL].** The store advertises, per claim, the validator class its sources permit. It never advertises a guarantee its weakest scope source cannot support.

## 4. Claim graphs, consistent cuts and early cutoff

**Definition II.5 (Claim graph).** Each claim c has own scope Q_c and parent claims c₁ … c_m, with g_c(D) = f_c(Q_c(D), g_{c₁}(D), …, g_{c_m}(D)). The graph is acyclic.

**Theorem 2 (compositional reuse with early cutoff) [DER; step machine-checked, X5: unsat].** Assume Theorem 1's A1–A4 for every node, with sufficiency now relative to (own scope, parent values). Assume further:
- **(i)** all of c's own scope answers and **all ancestor validations refer to one common snapshot or consistent cut** σ′;
- **(ii)** Q_c(D@σ′) = Q_c(D@σ);
- **(iii)** each parent's value at σ′ equals its stored value, whether because the parent was validated or because it was recomputed and came out unchanged.

Then g_c(D@σ′) = g_c(D@σ).
- *Proof:* induction in topological order. At each node, f_c receives identical arguments. ∎
- **Early cutoff** is case (iii) with recomputation: a recomputed parent that comes out unchanged stops propagation, as in the build-system early cutoff of Mokhov et al. (RES-01 [META]).

**Counterexample T2a (mixed snapshots) [X4: sat].** With the invariant x + y = 2 and values in {0, 2}, parent "x ≥ 1" is validated at σ₁ and parent "y ≥ 1" at σ₂. Their conjunction is true from the mixed reads, yet false at both σ₁ and σ₂. A common consistent cut is necessary for this *joint-state* guarantee, unless independence of the parents or another sound contract is proved (Order 008). Without one, the output is labelled per-source `historical@σ_i` or `unknown`. This generalizes C6 (read skew).

**Counterexample T2b [X5′: sat].** A valid parent does not make the child valid when the child's *own* scope changed. Both (ii) and (iii) are needed.

## 5. Authorization closure

**Definition II.6 (Scope closure).** Reg*(c) = Reg(Q_c) ∪ ⋃_j Reg*(c_j). A representation (summary) built from items S has Reg*(rep) = ⋃_{s∈S} Reg*(s).

**Lemma L5 (closure serve rule is non-revealing in the computability sense) [DER].** If p can read every region in Reg*(c) at serve time, then c's value is a function of data p may read. So serving c reveals nothing p could not compute itself.
- *Proof:* by Theorem 2's composition, g_c is a function of scope answers over regions in Reg*(c).
- This is a **sufficient** condition. Denying otherwise is **policy** (Order 007 P6): some values, such as public tautologies or authorized declassifications, are safe without it.
- **It is a value-computability argument, not full noninterference** (Order 008). It says nothing about timing, resource use, counts, ordering or cache-path channels. Those are governed by FOUNDATION §2.7 items 4–6, and the static-descriptor rule (§2.7 item 2) is required so that the deny decision itself does not leak.

**Counterexample L5a [X7: sat; X7′: unsat].** Checking only the child's *direct* scope serves a summary whose parent was derived from rows p cannot read. The closure rule denies it.

**Revocation.** Evaluate the closure against the ACL version inside the serve transaction, at the authorization point (FOUNDATION §2.7 item 8). Revocation changes servability, not validity (R01 CE9, unchanged by Order 007). **Correction (Order 008 AM4):** E001a §5.3 maintains *data-dependent* region membership ("partitions containing rows of category k"). Denial must instead use static policy descriptors (z3 G5).

## 6. Validator ordering (cheapest sound validator first)

**Proposition II.2 (ordering by cost per conclusive outcome) [DER; X6: unsat].** Let validators V₁ … V_n have costs c_i > 0 and independent probabilities q_i of reaching a *conclusive* verdict, with a terminal validator (replay or recompute) that has q = 1. Then running them in ascending c_i / q_i minimizes expected validation cost.
- *Proof:* adjacent exchange. Order (i, j) is no worse than (j, i) iff c_i·q_j ≤ c_j·q_i.
- *Use:* token check first (cheap; conclusive when the token is unchanged, with probability ≈ p), then witness (for *true* existential claims), then replay. `verify()` in `MVP_SLICE.md` §3 follows this order.
- *Caveat:* conclusiveness probabilities are usually correlated (a changed token raises the chance that replay shows a change). The ordering is then a heuristic [EMP].

## 7. What Part II does not settle

- Consistent cuts *across* sources without a common snapshot service. Only single-source snapshots are in scope for S1.
- Automatic synthesis of materiality certificates (II.4). They stay hand-written per template.
- Inference-channel leakage beyond the computability notion of L5, e.g. timing, or counts revealed by abstention patterns [backlog].
- Formal treatment of `hypothesis` items (probabilistic composition). Deferred, with typed uncertainty only (`FOUNDATION` §3.3).
