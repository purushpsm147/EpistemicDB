# Appendix — R01 errata (binding qualifications from Order 007)

**Source:** [Director decision 6179579892](https://github.com/purushpsm147/EpistemicDB/pull/11#pullrequestreview-6179579892) on R01 head `c1408f293e3573f6527b9bd19a53afa1ff70d397`. R01 (PR #11) is frozen; this appendix replaces any further R01 revision cycle. FOUND-01 uses R01 **only** as restated below.

| R01 item | As originally stated | Qualified statement (binding) | Where FOUND-01 uses it |
|---|---|---|---|
| P1 Indistinguishability | A validator using information I is unsound if two I-equal states disagree | It only forbids **SERVE** on an information class that contains a false world. Always abstaining is sound (and useless) | FOUNDATION §2.4 C1; §3.4 metric makes trivial abstention score 0 |
| P2 Completeness not observable | No observations entail Compl(q) | Restricted to a **false** Boolean positive query that has a compatible extension making it true. A true Boolean query is a counterexample to the universal statement (its witness proves completeness of a Boolean answer) | §2.1 contracts are inputs; C2/C2′ |
| P3 Static sufficiency decidable / cheap | TC entailment justifies absence "iff"; decidable and cheap | Completeness is **sufficient, not necessary**, as global TC entailment for an individual instance. **No general cheapness claim.** Exact theorem and complexity details from Razniewski & Nutt are **quarantined** until director verification | Not relied on. FOUNDATION states contracts as sufficient conditions only |
| P4 Temporal maintenance | Serving sound iff mediated no-write or irrelevance | A **sufficient conservative policy, not iff**. Re-evaluation at a fresh authoritative snapshot, or compensating writes, can preserve truth. Completeness is needed at the claimed snapshot, not necessarily throughout | Theorem 1 is stated as sufficient; validators include replay and recompute |
| P5 Certificate asymmetry | Sound reuse of nondeterministic derivations iff a checker exists | The checker is a **sufficient architecture, not necessary**. Trusted derivation or proof by construction is possible. Witness checking includes access and rule costs | §2.6 offers a checker **or** trusted derivation; §2.3 validator table includes access/rule cost |
| P6 Authorization | An unreadable region implies a validity verdict leaks; must deny | It does **not** imply every verdict leaks (public tautology, authorized declassification). Adopt conservative **deny as policy, not theorem**. A filter flag alone is insufficient evidence of source completeness | Definition 2.2 and I5 are marked [POL]; C3 notes flag ≠ completeness |
| Axes | — | Keep scope, truth, freshness and authorization **separate** | FOUNDATION §1 axis table |
| Product view | NARROW; library/gateway framing | Scoped absence/abstention and counter-evidence retrieval are **accepted as useful product capabilities without completeness guarantees**. A novelty-based "library-only" conclusion is **rejected** | DR-01 chooses A-on-C on utility grounds, not novelty; WE2 uses scoped absence and counter-evidence |
| H-R1 | Run after E001 G04 | Candidate FOUND-01 example only; no dependence on E001 G04 (E001 stopped); no execution | WE2 / acceptance criterion AC3 |
| H-R2 | Deferred | Deferred, no spend | MVP_SLICE §8 (deferred) |
| U1 | Backlog | Backlog as an explicit **source contract** | `completeness_contract` table (input) |

**Quarantined sources** (not relied on until director verification): Razniewski & Nutt exact theorem/complexity details; PostgreSQL row-level-security snippet quotes; Zelkova; Levy 1996; Doyle characterization; the first-order undecidability remark.
