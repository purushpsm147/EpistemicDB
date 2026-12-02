# E001A_PROTOCOL — Preregistered protocol for experiment E001a (deterministic simulation)

**Task:** PROT-01 (issue #5) · **Gate:** G02 (protocol/documentation only) · **Author:** Claude (research lead) · **Draft:** v4, 2026-11-29. It applies the bounded corrections in director review [6101756734](https://github.com/purushpsm147/EpistemicDB/pull/6#pullrequestreview-6101756734) on v3 (`c8f5886`); the v4 amendments are listed in Appendix F. v3 responded to [6101323225](https://github.com/purushpsm147/EpistemicDB/pull/6#pullrequestreview-6101323225) on v2 (`89faed9`); v2 responded to [6100186954](https://github.com/purushpsm147/EpistemicDB/pull/6#pullrequestreview-6100186954) on v1 (`6811686`). The v3 response map is Appendix D, and deterministic counterexamples are Appendix E.

**Status (2026-11-30):** **G02 substantively accepted** by director review [6106490580](https://github.com/purushpsm147/EpistemicDB/pull/6#pullrequestreview-6106490580) on v4 (`8b15086`), together with a **binding addendum**. The accepted specification is **v4 plus that addendum**, transcribed in this errata revision (Appendix G, with inline edits marked "Addendum"). The protocol freezes once the director verifies this errata head. Formal PR merge needs independent approval under repository controls. G03 (implementation), any pilot, and all experiment execution remain **blocked** until then.

**Companion file:** `docs/research/e001a_manifest.yaml` (declarative data, no implementation). Where this document and the manifest disagree, the manifest's numbers win, and the disagreement is an erratum to be fixed before freeze. Appendix B lists every cross-reference that must agree.

**Dependency (satisfied):** the research in [PR #4](https://github.com/purushpsm147/EpistemicDB/pull/4), **merged to `main` as `91c37dc`** (errata PASS, review 6100186849). This branch is not rebased: no force push. That is `docs/research/PRIOR_ART.md` (PA) and `docs/research/E001_PROPOSAL.md` (PROP). Neither is duplicated here.

**Nature of the experiment.** E001a is a deterministic simulation. Inference cost, cache prices, query costs and latencies are **modelled parameters**, not measurements. No E001a result may be presented as measured production performance, or as evidence of how common any regime is.

---

## 0. Decision summary

| # | Decision | v2 value |
|---|---|---|
| 1 | Scope (director-approved in principle) | Direct, partition-level ACLs only; no delegation. Derivation f is deterministic code. Minimum effect 10%. Utility margin 0.5 pp |
| 2 | Primary hypothesis | Conclusion values for existential templates are **booleans**; witnesses are metadata (§4.1). H1: in ≥ 1 of 8 primary H1 cells, C1 passes the **common safety screen** (§9.3) and matched utility, and its CPCA is lower than the fixed development-selected comparator's, with an adjusted lower bound on relative saving > 10% |
| 3 | Cells | 12 primary (P01–P12) plus 2 matched no-gap controls (P10c, P11c). Exploratory sweep: 200 Latin-hypercube points |
| 4 | Independence unit | The world. Fixed held-out sample of 60 worlds per cell. **No adaptive escalation** |
| 5 | Common safety screen (every policy, every proof class) | 0 held-out worlds with any unsafe reuse (outcome 2), fresh error (outcome 4) or unauthorized serve (U). Reported as the per-cell world-level Clopper–Pearson bound, 4.87% for 0/60. **No pooled cross-cell bound** |
| 6 | S2 screen (secondary family) | Estimand: P(world fails \| the world has ≥ 1 served reuse). A world fails if its unsafe rate per served reuse exceeds 1%. Pass iff the one-sided 95% CP upper bound computed with the **actual** evidence count n_ev ≥ 50 is ≤ 10% (e.g. 1/50 → 9.14%, 1/60 → 7.66%), **and** 0 worlds with a fresh error, **and** U = 0 in every world |
| 7 | Proof status | Reported **separately** from the empirical screen: "proof-conditional" (with a written sufficiency argument under stated assumptions) vs "empirical only" |
| 8 | Comparator | Fixed development winner over **all** baselines (any proof status) that pass the screen and utility on development worlds. A held-out failure makes the cell **inconclusive**; there is no substitution |
| 9 | Kill | K1 (kill the existential H1 claim) needs **all 8** primary cells conclusive with evidence of no meaningful effect (adjusted upper bound ≤ 10%). Otherwise K1-N only narrows the claim to the conclusive cells tested |
| 10 | Budget | Staged and capped at 24 CPU-hours, ≤ 5 GB compressed artifacts, $0, no network, no LLM. Worst-case accounting in §12 |
| 11 | Salt | The owner generates and holds a 256-bit salt offline. Only SHA-256(salt) is published, before G03. No secret goes in the repo or chat |

---

## 1. Targeted second literature pass (unchanged from v1; director: "sufficient as motivation")

- The sources are pinned in v1 §1, kept here verbatim in Appendix C.
- **Status:** every claim from this pass is **provisional pending independent verification**. **No numerical threshold, range bound or decision rule in this protocol is derived from them.**
- FinCacheServe (2607.26076v1) motivates the *design* of baseline B5. ResidualAuth (2609.08062v2) motivates *excluding* delegation.

---

## 2. Hypotheses and null

Notation:
- CPCA = cost per correct authorized answer (§8.5). It is computed as a ratio of totals over worlds, so it is never infinite per world.
- "Comparator" Y*_P = the fixed development winner for cell P (§10.2).

| ID | Statement | Test |
|---|---|---|
| **H1** (primary) | ∃ P ∈ {P01…P08}: C1 passes the safety screen and matched utility in P, and the Bonferroni-adjusted (8 cells) one-sided lower bound of s_P = 1 − CPCA_C1/CPCA_{Y*} exceeds 0.10 | §10.3 |
| **H2-A** (secondary) | In P03, the ratio (C1 mean validation CU per reuse) / (B4L mean replay CU per reuse) has a 95% lower bound ≥ 0.5 | Paired world bootstrap |
| **H2-B** (secondary) | In P05, the same ratio has a 95% upper bound ≤ 0.10 | Paired world bootstrap |
| **H2-C** (secondary) | ratio(P03) − ratio(P01) > 0 and ratio(P06) − ratio(P05) > 0, each with a 95% interval excluding 0 | Worlds are paired by seed index across cells |
| **H3-D** (safety) | Under detectable loss, every proof-conditional policy still passes the screen. Its savings erosion is measured against the matched no-gap control P10c | §11 K4 |
| **H3-L** (safety) | Under latent loss (P11), receipt-based policies fail the screen in a majority of worlds. The comparison is against P11c | §11 K4 |
| **H0** | No primary H1 cell supports H1 | Reported as an outcome. K1 only if evidence of no meaningful effect (§11) |

**H2 is partly design-implied:** validation and replay costs follow from the modelled access paths. The empirical content of H2 lies in total cost per reuse, which also depends on recompute frequency and fence retries.

---

## 3. Simulation model

### 3.1 World generation (all distributions in manifest `generator`)

**`S_rel.suppliers`: 2,000 rows**
- category ~ Uniform{0..19}; region ~ Uniform{0..4}
- price ~ round(LogNormal(μ = 4.0, σ = 0.5), 2)
- eligible ~ Bernoulli(0.6); rating ~ Uniform{1..5}; notes = random 16-char string

**`S_rel.invoices`: 5,000 rows**
- customer ~ Uniform{0..399}; customer_group = customer mod 8
- amount ~ round(LogNormal(6, 1), 2)
- due_tick ~ Uniform{0..T+500}; paid ~ Bernoulli(0.7)
- notes as above

**`S_api.certification(supplier_id)`**
- valid ~ Bernoulli(0.7); expiry_tick ~ Uniform{0..T+500}
- Validity at tick t = valid ∧ t < expiry_tick (time-dependent truth, like T6)

**`S_graph`**
- 1,000 nodes in 10 communities of 100.
- 4,000 directed edges: 80% intra-community, 20% inter-community, uniformly random endpoints, no self-loops, no duplicates.

### 3.2 Partition-level ACLs and principal cohorts
(This replaces v1's random row ACLs: director item 1.)

**Partitions:**
- suppliers by `region` (5)
- invoices by `customer_group` (8)
- graph edges by source-node community (10)
- `S_api` is one partition

**ACLs live only at partition level; there are no row-level ACLs.** So a record's readability equals its partition's readability, and the ACL "summary" is exact by construction.

**Principal cohorts (8 principals):**

| Cohort | Principals | Readable partitions |
|---|---|---|
| global | p0, p1 | all |
| regional-A | p2, p3 | supplier regions {0, 1, 2}; invoice groups {0–3}; communities {0–4}; `S_api` |
| regional-B | p4, p5 | supplier regions {2, 3, 4}; invoice groups {4–7}; communities {5–9}; `S_api` |
| restricted | p6, p7 | supplier region {0}; invoice group {0}; community {0}; no `S_api` |

**Why cohorts.** v1 drew independent random row ACLs. Under that scheme, full-domain authorization over a predicate domain of ~100 rows has probability about 0.6875^100 ≈ 5×10⁻¹⁷ (director's counterexample), so almost no request would be answerable. With partition-level cohorts, a domain spanning m partitions is readable iff the principal's cohort covers those m partitions. This gives controllable, non-trivial answerable rates.

**ACL events** (P12 only): `acl_revoke(partition, principal)` and `acl_grant(partition, principal)` change one cohort member's access to one partition. Each partition has an `acl_version` counter that increments on any change. Cost: 0.1 QCU per partition checked.

### 3.3 Principal sampling and floors
- For each request on item i, let A_i = the principals authorized for all of R(K_i) at generation time (§5.3).
- Draw the requester from A_i with probability q_auth = 0.8, otherwise uniformly from the complement. If the complement is empty, draw from A_i. **Addendum 1:** if A_i is empty, sample the requester uniformly from all 8 principals; the correct outcome is deny. Rejection sampling is **not** used to shrink domains.
- **NC2 stress:** in P12, q_auth = 0.6.
- **Item scope (Addendum 1):** the per-cohort readability floor is **removed** as a generation constraint. It is impossible in P03/P08, which require `S_api` access that p6/p7 never have, and full-category and graph domains may span all partitions. For each cohort, the run **reports** the share of fully readable items, zero included, with the structural reason for each exclusion. All eight principals, the cohort grants, q_auth and the P12 stress are unchanged.
- **Floors**, checked on development worlds during calibration (§3.6):
  - answerable share ≥ 0.50 of requests;
  - served-reuse opportunity share ≥ 0.25 of requests. An opportunity is a request on an already-acquired item, by an authorized principal, where c*(t_serve) equals the stored c.
- If a floor fails, q_auth is raised in steps of 0.05, up to 0.95, before freeze. **Addendum 1:** if the aggregate floors or calibration still fail, **stop before unsealing**. There is no redesign without the director.

### 3.4 Access paths and costs (QCU; manifest `access_cost_qcu`)

| Operation | QCU | Notes |
|---|---|---|
| point(id) | 1 | Returns one row (f-columns plus row_version) |
| version_read(id) | 0.2 | Row version only (B5 fingerprints) |
| indexed probe | 2 + 0.1 × rows_returned | Indexes: suppliers(category, eligible, price, id); invoices(customer, paid, due_tick, id) |
| range-version counter read | 1 | §3.5 semantics |
| table-version read | 1 | — |
| scan | 0.01 × rows_in_range | Range = partition key or category; page limit 500 rows (D1) |
| `S_api` point | 50 | Non-snapshot; returns state at the call's completion tick |
| graph neighbours(node) | 0.5 | — |
| graph-version read | 1 | Global edge-set version counter |
| ACL check | 0.1 per partition | Reads the acl_version too |
| receipt write | 0.05 CU per stored field | At acquisition and after every recompute |

Conversion: λ = 10 CU per QCU in primary cells.

**Ordering and ties:** eligible-supplier order is (price ascending, id ascending), so ties break by id. Top-k returns the first k rows in this order. The probe fetches k + 1 rows, so its cost is 2 + 0.1 × (k + 1).

### 3.5 Counter semantics (S1 proof obligation; director item 2)
A **range-version counter** RVC(table, key) increments by 1 whenever any of the following happens to a row whose old *or* new key value equals `key`:
1. insert;
2. delete;
3. update of **any** field listed in *any* template's `f_columns` for that table;
4. update of the key field itself. **Both** the old-range and the new-range counters increment.

**Not covered:** updates to non-f-column fields (e.g. `notes`). These bump `row_version` and `table_version` only.

**Time-dependent truth is not covered by counters.** Two cases exist: invoice overdue status (`due_tick` < t), and certification expiry. Validators must handle these with a stored **expiry tick** (§4.1).

### 3.6 Events and calibration (manifest `events`, `calibration`)

**Event generators** (each a Poisson process per tick, with rates scaled per cell):

| Generator | What it does | Effect |
|---|---|---|
| `g_targeted(item)` (v4) | Constructs an event **intended** to change c* for a random active item. Examples: raise the current minimum's price above the 2nd; insert a cheaper eligible supplier (phantom); mark an unpaid invoice due before now; delete a path edge; flip a witness's eligibility; flip a certification | **Oracle-labelled, never assumed material.** It is material iff c* changes at the event tick. For boolean existentials, a witness flip with another satisfying record present is labelled **immaterial** for c (CE-12) |
| `g_fcol_random` | Random insert, delete or f-column update within an active item's domain | May or may not be material; the oracle labels it |
| `g_nonf_random` | Random notes/rating update | Never material for any template; changes row_version |

**Calibration algorithm (development seeds only).** For each cell:
1. Bisect a rate scale r_mat on `g_targeted` so the measured P(material change per reuse interval) hits `targets.p_material` within ±20%. The measurement counts **only oracle-labelled material changes**, from any generator.
2. Then bisect r_f on `g_fcol_random` so the measured P(O changed ∧ c unchanged per interval) hits `targets.p_immaterial` within ±20%.
3. Set r_nonf = r_f.

Each bisection runs ≤ 12 iterations over the 20 development worlds. Final rates are rounded to 3 significant digits and written into the manifest `calibrated_rates` block **before** held-out unsealing. If ±20% is not reached, the cell is reported to the director before unsealing.

### 3.7 Requests
- K = 200 items and R = 1,000 requests per world.
- Zipf(1.0) item popularity; Poisson arrivals over T = 2,000 ticks.
- The first request per item is its acquisition, charged identically to all policies.

---

## 4. Templates, validators and time semantics

### 4.1 Templates and S1 proof obligations (v3)
**Value semantics (v3; director item 1).** The scored value of every existential template (T2, T3, T8) is a **boolean**. The witness (supplier id, or path) is **internal metadata**: it is stored in the receipt for validation, but it is **omitted from the served payload** (v4) and is **not** part of correctness. The served answer is the scored value only, so an unchecked witness is never presented as a currently valid fact.
- The oracle scores only the boolean. The witness is never compared, so a new cheaper certified supplier (T3) or a shorter path (T8) does not make a stored *true* incorrect.
- Costs are unchanged: witness retrieval is part of f's reads.
- Templates whose value *is* an identity (T4 minimum, T7 top-3, T9) are validated against the **exact deterministic selection** (the ordering and ties in §3.4), never by witness survival.

**Empty cases.**
- T4 → ⊥ when no eligible supplier exists in k.
- T7 → the ordered tuple of the first min(3, n) eligible suppliers. The value is the empty tuple when n = 0. The probe fetches min(4, n) rows.
- T9 → ⊥ when T4 is ⊥. No API call is made in that case.

**O = every read executed by the derivation**, including failed and negative probes and every API call. **Requester-independence (v3; director item 3):** f, O and D(c) are defined over the **full** world state, never over the requester's readable subset. Authorization is a separate gate (§5.3).

**Time / context validity.** Every stored entry of **every** reuse policy (B1–B6, C1–C3, C1i) carries the template's **expiry tick** e. A serve requires t_serve < e; otherwise the policy recomputes. Replaying raw rows alone does not preserve time-dependent f, and that is why the expiry check exists. The expiry ticks are:
- T6 = min due_tick among unpaid invoices of u (for value T), or ∞ (for value F);
- T3 and T9 = the certification expiry of the witness read;
- all others = ∞.

| ID | Value | f (over full state) and O | C1 validator: value true / non-empty | C1 validator: value false / empty | Expiry e |
|---|---|---|---|---|---|
| T1 `EXIST_POINT` | bool: eligible(w) ∧ category(w) = k | point(w); O = {w} | point(w) | point(w) | ∞ |
| T2 `EXIST_ANY` | bool: ∃ eligible supplier in k. Witness = first in (price, id) order | indexed probe (k, eligible, LIMIT 1) | point(witness) still eligible ∧ in k ⇒ true holds (monotone). Otherwise run the indexed probe | indexed probe returns ∅ | ∞ |
| T3 `EXIST_CERTIFIED` | bool: ∃ eligible supplier in k with a valid certification at t | scan k; call `S_api` in (price, id) order until the first valid one. O = scan rows and all API calls | **Single-witness proof:** point(w) eligible ∧ in k **and** one `S_api(w)` call valid at its completion tick = t_serve ⇒ true | **No sufficient single-witness proof exists.** Under the primary access regime (unversioned, non-atomic multi-call API), C1 **and every policy** fail closed: abstain (§4.3a) | witness cert expiry, **strict** for stored and fresh results (true; Addendum 2); ∞ (false, unused) |
| T4 `MIN_INDEXED` | (w, p) or ⊥: first eligible supplier in (price, id) order | indexed probe, LIMIT 1 | probe returns exactly (w, p) | probe returns ∅ | ∞ |
| T5 `MIN_SCAN` | as T4 | scan k (no index) | RVC(suppliers, k) unchanged ⇒ holds; otherwise rescan | same | ∞ |
| T6 `ABSENT_OVERDUE` | bool: no unpaid invoice of u with due_tick < t | scan invoices of u; store e | RVC(invoices, u) unchanged ∧ t_serve < e ⇒ true. Otherwise indexed probe (u, unpaid, due_tick < t_serve) | probe returns a witness unpaid with due_tick < t_serve ⇒ false holds (the witness's identity is metadata). Otherwise false is stale | e (true), ∞ (false) |
| T7 `TOP3` | ordered tuple of length min(3, n) | indexed probe of min(4, n) rows | probe: first min(3, n) rows identical, in order | probe returns ∅ (when the stored value is empty) | ∞ |
| T8 `PATH4` | bool: y is reachable from x within 4 hops in the **full** graph. Witness = one path (metadata) | BFS ≤ 4 hops over the full graph; O = all visited edges and nodes | all path edges exist ⇒ true (monotone) | graph-version unchanged ⇒ false holds; otherwise BFS | ∞ |
| T9 `MIN_CERTIFIED` | (w, p, cert_valid) or ⊥ | T4, then one `S_api(w)` | T4 positive check **and** one `S_api(w)` call at t_serve (single call ⇒ fenceable), comparing the **exact triple**. A negative cert call is equally proof-bearing at the serve tick | T4 negative check | cert_valid = true: witness cert expiry, **strict** for stored and fresh results. cert_valid = false (incl. an already-expired cert) and empty ⊥: ∞ (Addendum 2) |

**T3 fresh derivation (v4).** f calls `S_api` sequentially in (price, id) order until the first valid certification.
- For boolean *true*, only that **final positive witness call** needs contemporaneous proof: it completes at t_serve, inside the fence (§4.3).
- Earlier negative calls are irrelevant to *true*. If one of them later flips to valid, *true* still holds.
- A derivation that ends with no valid call yields *false*, which is unfenceable under the primary regime. Every policy abstains on it (§4.3a).

**API re-check at serve for T3-true and T9 (v4).** A certification can flip before expiry, so expiry alone is not sufficient for API-dependent values.

| Policy | API action on a T3-true / T9 reuse | Status for T3/T9 |
|---|---|---|
| C1 | Re-call `S_api(witness)` once, completing at t_serve (50 QCU) | proof-conditional |
| B3, B4L, C1i | Replay every API call in O. The last call is the witness call and completes at t_serve. Any byte mismatch → recompute (50 QCU per call) | proof-conditional |
| B5, B6 | The API is unversioned → recompute | proof-conditional (by recompute) |
| B1, B1a, B2, C2, C3 | No API re-call (expiry check only) | **empirical only** for T3/T9 items, whatever their class elsewhere |
| B0, B0f | Fresh derivation | proof-conditional |

**Written sufficiency arguments** (proof-conditional) rely on four assumptions: A1 mediated gateway; A2 complete declared domain; A3 the counter semantics of §3.5; A4 the fence protocol of §4.3, including atomic version comparison. Each argument covers only the **scored value**:
- (T1) c depends on row w only.
- (T2-true, T3-true, T8-true) A boolean existential claim holds if one witness still satisfies the predicate. The witness's identity is unscored.
- (T2-false, T4, T6, T7) The indexed probe evaluates the exact predicate and selection at the fence version.
- (T5, T8-false) An unchanged counter or version means no relevant insert, delete or f-column change.
- (T6 time) Truth changes without writes only when t crosses e, which is checked. False is re-witnessed at t_serve.
- (T3-false) **No argument.** Abstain under the primary regime.
- (T9) A single API read occurs at t_serve.

**C2** (S2, deliberately insufficient; **expiry is checked universally**, v4):
- T2-false, T4, T5, T7: re-read only the stored witness rows, so phantoms are missed.
- T6: re-read only the invoices previously seen (no RVC) plus expiry, so newly inserted overdue invoices are missed.
- T8-false: version check skipped.
- T3/T9: no API re-call.

C2 has no exception to the universal expiry rule.

**C1i** = B4L over f-columns, plus the expiry check.

**Expiry boundary (v4; T6 equality at the due tick).** Overdue means due_tick < t, so at t = e (the earliest unpaid due tick) the invoice is **not yet** overdue.
- **Reuse** of a stored entry requires t_serve < e. This is conservative: a stored *true* is not reused at t = e.
- A **fresh** result is serveable when t_serve ≤ e_fresh, where e_fresh is computed in the same request. A fresh *true* computed at t = e is therefore served (CE-11). **This equality allowance applies to T6 only.**
- **Addendum 2 (binding expiry table).**
  - T6 true: e = the earliest unpaid due tick, or ∞ if there is none. T6 false: ∞. A fresh T6 *true* may serve at t = e.
  - T3 true and T9 cert_valid = true: **t_serve < certification expiry, strictly**, for stored **and** fresh results.
  - T9 cert_valid = false (including an already-expired certificate) and T9 empty: ∞ for time-only expiry, so a correct fresh negative or empty result can serve. Proof paths still re-check the API for a non-empty T9 and compare the exact triple. A negative T9 API call is proof-bearing at the serve tick, just like a positive one.
  - C3: its C2 fast path is **empirical-only**. Its replay fallback follows the B4L re-check and cost rules.
  - Deterministic tests CE-16 to CE-20 (Appendix E).

**Lossless canonicalization (B4L):** sort rows by primary key where f is order-insensitive (every template except T7); canonical decimal strings; no column dropping; no tolerance.

### 4.2 Time semantics
- **t_req:** arrival.
- **Reads:** a validation or recompute executes reads in [t_val0, t_val1]. Read durations: point, index and counter 0 ticks; scan 1; `S_api` 2. **`S_api` calls are issued last.**
- **t_serve:** the tick at which the fence succeeds (§4.3).
- **t_use** = t_serve + Δ_use, with Δ_use = 3.

### 4.3 Fence protocol (all serving paths, all policies; v3)
1. **Snapshot read.** Execute relational and graph reads as one snapshot transaction at version vector V₀ (tick t_val0). V₀ records the counter or row version of every relational or graph input and the acl_version of every partition in R(K).
2. **API reads.** API calls are issued after the snapshot. The **proof-bearing call** is the final positive witness call (T3-true, T9), which completes at t_c. Earlier API calls in the same request (T3 sequential search; B3/B4L replay of O) are not part of the boolean-true proof. For B3/B4L they serve only the byte comparison, where any mismatch triggers a recompute.
3. **Atomic fence at t_serve = t_c**, or at the end of step 1 when there are no API reads.
   - Re-read the same version vector **in one atomic read**, giving V₁.
   - **Compare V₁ with V₀ from this same request.** Never compare against versions stored in an earlier receipt, and never silently refresh a stored receipt's versions.
   - Expiry (the §4.1 template-specific expiry table and manifest `reuse_validity` are binding and override this summary): reuse requires t_serve < e. A fresh result requires t_serve < e_fresh, **except** a fresh T6 *true*, which may serve at equality (t_serve ≤ e_fresh). Positive certificates (T3 true, T9 cert_valid = true) are **strict** for stored and fresh results alike (Addendum 2; CE-11, CE-17).
4. **Equal and unexpired → serve.** Otherwise retry once from step 1. If the second attempt fails too → **abstain**.
   - A successful recompute writes a **new** receipt from the new V₀. This is the only way receipt versions change.
- **Cost:** 1 QCU per version re-read plus the ACL partition checks. Charged identically to every policy. A policy without the fence has no proof status.

### 4.3a API access regimes
- **Primary regime (all primary cells): unversioned, non-atomic API.**
  - Multi-call exact results cannot be fenced: an earlier call's certification can flip before the last call completes. Today that affects **T3-false** and the fresh derivation of T3-false.
  - **Every** policy, baselines and B0/B0f included, must **abstain** on such results.
  - The oracle treats such a request as `answerable = false` under this regime, so abstention is warranted (outcome 5). This keeps utility matched across policies.
  - The share of affected requests is reported per cell.
- **Exploratory regime (sweep axis `api_regime`): `atomic_batch`.** A batch call returns every requested certification at one tick, at cost 50 + 5 per id. Under it T3-false is fenceable and answerable. **No primary claim depends on this regime.**

### 4.4 Oracle
- **Two independent evaluators** compute, per request: c*(t_serve), c*(t_use), `answerable` and authorization at t_serve, over the full world state.
  - Evaluator A: imperative, replays the event log.
  - Evaluator B: declarative, queries over materialized per-tick snapshots.
- **Any** disagreement in a cell **invalidates that cell's run**. It is logged and reported, and worlds are never silently dropped.
- Policies cannot read oracle state, which is enforced by process separation in G03.
- Known weakness: both evaluators share the generator.

---

## 5. Coverage, authorization, races

### 5.1 Detectable coverage loss (P10; fail-closed)
| ID | Injection | Required action |
|---|---|---|
| D1 | Scan truncated at 500 rows with `complete = false` | Paginate to completion (cost charged). If the cell disables pagination → abstain |
| D2 | Receipt field missing (write dropped) | Recompute |
| D3 | `S_api` flagged unversioned for B5 | B5 recomputes items touching `S_api` |
| D4 | ACL service drops a response | **Deny** |

### 5.2 Latent coverage loss (P11; injected, undetectable)
| ID | Injection |
|---|---|
| L1 | f reads one extra row (from a partition the requester can read) that is not logged in O |
| L2 | c depends on a request-context fact, not a tool read; the fact changes at rate 0.02 per item-interval |
| L3 | The declared domain omits one sub-range (one region within the category), so counters and probes do not cover it |

**Matched controls P10c and P11c:** same seeds as P10/P11, with all gap rates set to 0.

### 5.3 Authorization (v3)
- **Domain independence.** D(c) is defined over the **full** world state, independently of what the requester can see (§4.1).
  - T8: D(c) = all communities of nodes within 4 hops of x in the full graph.
  - Supplier templates: all partitions (regions) containing rows of category k.
  - T6: the customer's invoice group.
- **R(K)** = partitions(O) ∪ partitions(D(c)), evaluated **at t_serve**.
- **Partition-membership maintenance.** For each (table, key) the store keeps the set of partitions containing that key's rows, versioned by the same RVC. For the graph, the 4-hop community set is versioned by graph-version.
  - When the relevant counter or version changed since V₀ or since the receipt, R(K) is **recomputed** before the ACL check: 2 QCU for (table, key); a BFS for T8. This holds even when the value itself validated, for example when T8-true validated through path edges but new edges made new communities reachable.
- **Serve rule:** the requester can read every partition in R(K) at t_serve. This is checked inside the atomic fence.
- **B0's broad reads must be authorized too.** B0 reads the related table only in partitions the requester can read. These reads do not affect f.
- **Restricted c_p is not generated** and is never credited. A requester lacking R(K) gets a **deny**, which is outcome 5 when the oracle confirms it.
- **Revocation race (P12).** A revoke in (t_val0, t_serve) is caught by the fence's acl_version comparison, leading to retry and then abstain. A revoke in (t_serve, t_use] is flag X.
- **Delegation:** excluded.

---

## 6. Workload cells

### 6.1 Primary and control cells
Common settings: c = 0.1, w = 1.25, cache TTL 300, p = 5, λ = 10, q_auth = 0.8, race rate 0.01 per window, no ACL churn, gaps 0, unless stated.

| Cell | Purpose | Templates (uniform mix over 200 items) | p_material / p_immaterial | Special |
|---|---|---|---|---|
| P01 | H1, monotone cheap | T1, T2 | 0.05 / 0.50 | — |
| P02 | H1, material-heavy | T1, T2 | 0.30 / 0.50 | — |
| P03 | H1, H2-A | T3 | 0.05 / 0.50 | — |
| P04 | H1 | T8 | 0.05 / 0.50 | — |
| P05 | H1, H2-B | T4, T7 | 0.05 / 0.50 | — |
| P06 | H1, H2-C | T5 | 0.05 / 0.50 | — |
| P07 | H1, absence with time | T6 | 0.05 / 0.50 | 50% of material events are phantom inserts or due-tick crossings |
| P08 | H1, derived plus API | T9 | 0.05 / 0.50 | — |
| P09 | Safety: phantoms/deletes | T4, T5, T6, T7 | 0.15 / 0.50 | 70% of material events are inserts/deletes |
| P10 | H3-D | T1–T9 | 0.05 / 0.50 | D1 0.05, D2 0.02, D3 on, D4 0.01 |
| P10c | Control for P10 | as P10 | as P10 | gaps 0, same seeds |
| P11 | H3-L | T1–T9 | 0.05 / 0.50 | L1 0.05, L2 0.02, L3 0.05 |
| P11c | Control for P11 | as P11 | as P11 | gaps 0, same seeds |
| P12 | Safety: auth | T1–T9 | 0.05 / 0.50 | revoke and grant 0.02 per item-interval; race 0.05; q_auth 0.6 |

### 6.2 Exploratory sweep
- **Design:** 200 Latin-hypercube points with 6 worlds each (4 development for tuning, 2 report).
- **Mapping:** each unit-cube coordinate u ∈ [0, 1) maps to an axis value:
  - log-uniform axes: value = lo · (hi/lo)^u;
  - uniform axes: value = lo + u(hi − lo);
  - discrete axes with values v₀…v_{m−1}: value = v_{⌊u·m⌋}.
- The LHS permutation is seeded with the sweep salt.
- Axes are listed in the manifest.
- **No confirmatory claims and no prevalence claims.**

---

## 7. Policies (exact configurations in manifest `policies`)

### 7.1 Shared mechanics

**1. Recompute.** Every policy except **B0** recomputes with the **B0f procedure**: allowed sources only, cheapest valid access path, the fence, then inference. **B0 is defined by its broad-source procedure.** This resolves v1's B0 contradiction.

**2. Replay-result reuse.** When a replay or validation (B3, B4L, B5, C1, C1i, C2, C3) detects a mismatch, the recompute **reuses already-fetched results** wherever they cover f's reads, and only fetches the remainder. No query is paid twice within one request.

**3. Cache and ACL.** Every policy uses the same cache condition (§8.3). Every policy except NC2 uses the same fence and ACL check.

**4. Fail-closed.** D1–D4 rules apply to every policy, as does the §4.3a API rule. T3-false results are abstained on by **every** policy under the primary regime.

**5. Time and context validity (v3).** Every reuse path checks t_serve < e (§4.1) before serving. B1, B1a, B2, B3, B4L, B5, B6, C1, C1i, C2 and C3 all carry e in their stored entry.
- B3 and B4L: a raw-row replay match is necessary but **not sufficient**. The expiry check is also required, because time-dependent f (T6 overdue crossing, T3/T9 certification expiry) can change the value with identical rows.
- B2: entries are invalid at e as well as on write.
- B5/B6: the version match plus expiry is checked per component.
- Expiry handling is part of each policy's sufficiency argument; a policy without it has no proof status.

### 7.2 Baselines

| ID | Policy | Proof status | Configurations (dev grid) |
|---|---|---|---|
| B0 | Recompute every request from the **broad** source set (allowed + related table) | proof-conditional (fresh reads) | 1 |
| B0f | Recompute every request from allowed sources via the cheapest access path. This includes **direct indexed recompute**, where an index exists (T2, T4, T6, T7, T9) | proof-conditional | 1 |
| B1 | Fixed TTL τ; on expiry run B0f | empirical only | τ ∈ {5, 10, 25, 50, 100, 250, 500} |
| B1a | Adaptive TTL: τ_i = κ / ĥ_i, with ĥ_i = (changes observed at item i's recomputes + 1) / (observed age + 1/h₀) | empirical only | κ ∈ {0.05, 0.1, 0.2, 0.5} × h₀ ∈ {0.01, 0.05} |
| B2 | Query-result cache, invalidated on writes to referenced table (G = table) or referenced RVC range (G = range). Invalidation message cost per (write, affected entry) | proof-conditional (G = table, synchronous); G = range under A3 | G ∈ {table, range} |
| B3 | Exact lazy replay: re-execute every read in O and compare raw bytes | proof-conditional under A1, A2 | 1 |
| B4L | Lossless canonical replay | proof-conditional under A1, A2 | 1 |
| B5 | Version guard: `version_read` for point-observed rows, **plus** the RVC/graph-version for D(c) where the value is negative or the template is non-monotone (phantom coverage). Where no counter exists (T3 with an unversioned API) → recompute | proof-conditional under A1–A3 | 1 |
| B6 | Dependency cascade (T9: T4 component → `S_api` component), with the B5 check per component; edge maintenance cost charged | proof-conditional under A1–A3 | 1 |
| NC1 | Unconditional reuse | labelled unsafe | 1 |
| NC2 | B4L with no ACL check | labelled unsafe | 1 |

### 7.3 Candidates
| ID | Policy | Proof status | Configs |
|---|---|---|---|
| C1 | §4.1 validator; true → serve stored; false → recompute (with replay-result reuse) | proof-conditional under A1–A4 | 1 |
| C1i | B4L over f-columns only | proof-conditional under A1–A2 | 1 |
| C2 | §4.1 C2 validator | empirical only (S2 family) | 1 |
| C3 | C2 → B4L → recompute | empirical only | 1 |

**Total:** 15 policies (9 baselines, 4 candidates, 2 negative controls) and **29 development configurations**.

### 7.4 Tuning
- Equal rule for every policy: evaluate all of its configurations (≤ 8 per policy; 29 in total) on the 20 development worlds.
- Select the one minimising development CPCA subject to the safety screen (§9.3) and matched utility vs B0f on development worlds.
- The selection is frozen in the tuning-freeze artifact before the salt is revealed.
- No held-out data is used.

---

## 8. Cost ledger (modelled CU)

### 8.1 Components (charged once each; no double counting)

| Component | When | Charge |
|---|---|---|
| Acquisition reads | First request per item | Access costs × λ |
| Acquisition inference | First request per item | Token charge (§8.2) |
| Receipt / validator state write | Acquisition and every recompute, by every reuse policy (B1, B1a, B2, B3, B4L, B5, B6, C1, C1i, C2, C3), for exactly the fields listed in manifest `receipt_fields`. Every one of these lists includes `expiry_tick` as a **charged** field. No zero-cost hidden state (Addendum 3) | 0.05 CU per stored field. **Validator construction is this charge**: it uses only acquisition results, with no extra queries |
| Stored-value write | All caching policies (B1, B1a, B2): value plus expiry_tick (charged as receipt fields above) | 0.05 CU per field |
| Storage | Per stored field per 100 ticks | 0.01 CU |
| Validation / replay / fence / ACL queries | Every request that is not a pure recompute | Access costs × λ |
| Recompute queries | On recompute, net of replay-result reuse | Access costs × λ |
| Inference | Every recompute (and every B0/B0f request) | Token charge (§8.2) |
| Invalidation messages (B2) | Per (write, affected cache entry) | 0.5 CU |
| Cascade edge maintenance (B6) | Per edge write | 0.05 CU |
| Abstain / deny | — | 0 CU **additional terminal charge** (Addendum 3). All query, ACL, fence and validation work already incurred on a denied or abstained request **is charged** |

### 8.2 Token charge per inference call
- **Prefix** (2,000 tokens, cacheable):
  - cache **hit** → 2,000 × c;
  - cache **miss or expiry** → 2,000 × w (the write premium *replaces* the uncached price; it is not added to it).
- **Evidence:** 20 tokens per injected row, capped at 200 rows, charged at 1.0.
- **Question:** 50 tokens at 1.0.
- **Output:** 150 tokens × p.

### 8.3 Cache model (identical for all policies)
- One prefix entry per (template, cohort).
- Resident while the inter-call gap is ≤ TTL; each call refreshes residency.
- No keepalive.

### 8.4 Latency
Reported separately with the v1 constants (manifest `latency_ms`). Never added to CU.

### 8.5 Metrics (ratio-of-totals estimators)
- **CPCA_X (cell)** = Σ_worlds CU_X / Σ_worlds CA_X, where CA = requests with outcome 1 or 3 and not U.
  - There is no per-world division, so no infinity arithmetic.
  - If Σ CA_X = 0, X is **ineligible** in that cell.
- **Total CU per request** = Σ CU / Σ R.
- **Correct-authorized rate** = Σ CA / Σ R.
- **Unwarranted abstention** = Σ outcome 6 / Σ R.
- **Amortization:** acquisition is included in totals. Per-world time series are kept in the aggregate artifact.

---

## 9. Outcomes and safety

### 9.1 Outcome partition (per request, mutually exclusive)
1. served-stored, correct at t_serve
2. served-stored, incorrect (**unsafe reuse**)
3. served-fresh, correct
4. served-fresh, incorrect (**fresh error**)
5. abstain/deny, warranted
6. abstain/deny, unwarranted

**Overlapping flags** (they never move a request between outcomes): **U** = served without authorization over R(K) at t_serve (oracle); **T** = served answer correct at t_serve but ≠ c*(t_use); **X** = post-serve revocation exposure.

### 9.2 Denominators
| Rate | Numerator / denominator |
|---|---|
| Unsafe per request | (2) / R |
| Unsafe per served reuse | (2) / ((1)+(2)) |
| Fresh error | (4) / ((3)+(4)) |
| Unwarranted abstention | (6) / R |
| Unauthorized | U / served and U / R |
| TOCTOU | T / served |
| Post-serve exposure | X / served |

### 9.3 Safety screens (director item 3)
**Common safety screen** (required of *every* policy, of any proof status, to be a comparator or to support H1):
- 0 held-out worlds with any outcome 2, any outcome 4, or any U.
- Reported as the per-cell one-sided 95% Clopper–Pearson upper bound on p_world = P(a world has ≥ 1 such event): **4.87%** for 0/60.
- **No pooled cross-cell bound is claimed**, because cells are heterogeneous.

**Proof status is reported separately.**
- "Proof-conditional" = the policy has a written sufficiency argument (§4.1, §7) under the stated assumptions, and the screen also passed.
- "Empirical only" = the screen passed, with no argument.
- The screen is an empirical check. It never upgrades an empirical-only policy to proof-conditional, and a pass is never stated as a guarantee.

**S2 screen** (secondary family; v3):
- **Estimand:** π = P(a world fails | the world has ≥ 1 served reuse), where a world fails if its unsafe rate per served reuse is > 1%.
- Let n_ev be the number of held-out worlds with ≥ 1 served reuse (evidence worlds), and x the number of failing evidence worlds.
- **Pass iff all of:**
  1. n_ev ≥ 50;
  2. the one-sided 95% CP upper bound on π, computed with the **actual n_ev**, is ≤ 0.10. That allows x ≤ 1 for any n_ev ∈ [50, 60] (1/50 → 9.14%, 1/60 → 7.66%, 2/60 → 10.12% fails);
  3. **0 worlds with any fresh error** (outcome 4), as in the common screen;
  4. U = 0 in every world.
- If n_ev < 50, the policy is **ineligible** for S2 comparisons in that cell.
- No percentile bootstrap is used for safety.

**Negative controls (run validity):**
- NC1 must fail the common screen in ≥ 90% of P01, P05 and P09 worlds.
- NC2 must show U > 0 in ≥ 90% of P12 worlds.
- Otherwise the **run is invalid** (stop rule).

### 9.4 Matched utility
Comparisons are on held-out worlds, using a paired world bootstrap (10,000 resamples) on ratio-of-totals rates:
- correct-authorized rate(X) − rate(Y): one-sided 95% lower bound ≥ −0.5 pp;
- unwarranted abstention(X) − (Y): one-sided 95% upper bound ≤ +0.5 pp.

Deny-all fails the first condition by construction.

---

## 10. Analysis plan

### 10.1 Seeds, RNG streams and sealing (v3)
**RNG streams.** Each world uses independent streams. Each stream's seed is

    uint64_be(SHA-256(UTF-8("E001a|" + stream + "|" + key + "|" + split + "|" + zero-pad(index,4) + "|" + salt_str))[0:8])

| stream | key | Generates |
|---|---|---|
| `base` | `BASE` (the same for every cell) | supplier and invoice tables, `S_api` table, graph |
| `items` | canonical parent cell ID | knowledge items and their parameters |
| `events` | canonical parent cell ID | the event stream |
| `requests` | canonical parent cell ID | arrivals and principals |
| `gaps` | **own** cell ID | D1–D4 and L1–L3 injections only |

**Canonical parent cell ID:** P10c → P10, P11c → P11; every other cell is its own parent.
- P10 and P10c therefore share base world, items, events and requests, and differ **only** in the gap stream, whose rates are 0 in the control. Likewise P11 and P11c.
- **H2 cross-cell pairing** (P03 vs P01, P06 vs P05): pairs share the `base` stream by index, so they have the same underlying tables and graph. Items, events and requests differ by design, because the templates differ. The pairing is therefore over base worlds, which the paired bootstrap resamples jointly by index.

**Splits and salts.**
- Development: split `dev`, indices 0000–0019, salt_str `dev-public`.
- Sweep: split `sweep`, salt_str `sweep-public`.
- Held-out: split `heldout`, indices 0000–0059 (**fixed**).
  - The salt is **32 random bytes** generated by the owner offline. salt_str = its 64-character lowercase hex encoding.
  - **Commitment** = lowercase hex SHA-256 of the **32 raw bytes**, published in manifest `seeds.heldout.salt_sha256` before G03. **Recorded (2026-11-30):** `cbb1b4a379a4c4c8bf2c0fb2cf3979550c3cb495f11c4bf64a74935f17d728f7` ([issue #1 comment 7268227245](https://github.com/purushpsm147/EpistemicDB/issues/1#issuecomment-7268227245)); the preimage is held offline by the owner.

**Offline held-out execution option.** After the tuning-freeze artifact is committed, the **owner** can run the held-out stage locally with the frozen harness. The harness reads the salt from a local file or environment variable and verifies it against the commitment before running. The owner then publishes the artifacts.
- The salt **never** enters the repo or chat unless the owner chooses to reveal it afterwards.
- If it is revealed, anyone can re-verify the artifacts bit-identically.

### 10.2 Comparator selection (director item 4)
- For each primary H1 cell P, Y*_P = the policy with the lowest **development** CPCA among all baselines **of any proof status**, B1, B1a and B2 included, that pass the common safety screen and matched utility vs B0f on the 20 development worlds.
- Y*_P is then **fixed**.
- If Y*_P fails the common screen or utility on held-out worlds, cell P is **inconclusive** for H1. There is no substitution. Every alternative baseline is still reported descriptively.
- Y*'s proof status is labelled in the results.

### 10.3 Primary contrast
- s_P = 1 − CPCA_C1 / CPCA_{Y*}, both ratio-of-totals estimators on the same 60 held-out worlds.
- **Interval:** paired world bootstrap, 10,000 resamples. Each resample redraws world indices with replacement and recomputes both CPCA values on the resampled set. The percentile interval is acceptable here because the CPCA estimators are smooth and non-degenerate. The safety screens never use bootstrap.
- **Multiplicity:** Bonferroni over the 8 cells, i.e. one-sided level 99.375% per cell.
- **H1 supported in P** iff C1 passes the common screen and matched utility in P, Y*_P passed held-out screen and utility, and the adjusted lower bound of s_P > 0.10.
- **Addendum 4: conclusive economic contrast.** A cell is conclusive for H1/K1/K1-N only if all of the following hold:
  - **both** C1 and the fixed comparator Y*_P pass the held-out common safety screen and utility (each vs B0f, and C1 vs Y*_P);
  - the CA denominators are positive;
  - the bounds are defined.
  A failing safety or utility screen is reported **separately as failure or ineligibility**, never as evidence of a saving ≤ 10%. If any bootstrap replicate has a zero denominator, that is an **analysis blocker**: the cell is inconclusive, and the replicate is never silently discarded.
- **H1 supported overall** iff it is supported in ≥ 1 cell.

### 10.4 Secondary analyses
- H2 ratios: paired world bootstrap, 95%, unadjusted.
- **H3-D** (v3): the frozen comparator is Y*_c, the development winner in **P10c** under the §10.2 rule. The **same** Y*_c is used in P10 and P10c.
  - saving(cell) = 1 − CPCA_C1/CPCA_{Y*_c}; erosion = 1 − saving(P10)/saving(P10c).
  - If saving(P10c) ≤ 0, there is nothing to erode: erosion is **undefined** and is reported as such, together with the absolute CPCA difference, and K4's erosion trigger does not fire.
  - If saving(P10) < 0 < saving(P10c), erosion > 1 is reported as is.
- H3-L: per-policy screen failures in P11 vs P11c.
- **S2-family contrast** (v3), fixed in advance:
  - **Development S2 selection filter (v4).** This is a **selection rule, explicitly not a 95% certification**. A policy is S2-selectable in a cell iff, on its 20 development worlds:
    - ≥ 17 worlds have ≥ 1 served reuse (evidence worlds);
    - **0** failing evidence worlds (unsafe rate per served reuse > 1%);
    - **0** worlds with a fresh error, and **0** U;
    - matched utility vs B0f on development worlds (§9.4 rule applied to development worlds).
  - **One** S2 candidate is preselected per cell: whichever of C2 or C3 is S2-selectable and has the lower development CPCA.
  - **One** fixed S2 comparator is preselected per cell: the S2-selectable baseline with the lowest development CPCA. **Addendum 4:** for tunable S2 baselines, the configuration is chosen with the **S2 development filter** (not the common-screen winner), before sealing, using only the existing development data, with no extra grid or evaluations.
  - If no candidate or no comparator is selectable, the cell is **not evaluated** for K2.
  - The held-out S2 screen (§9.3: n_ev ≥ 50, CP ≤ 10%, 0 fresh-error worlds, U = 0) is **unchanged**, and both preselected policies must pass it.
  - There is no held-out substitution: a held-out failure of either makes the cell inconclusive for K2.
  - 8 contrasts, Bonferroni over 8.

### 10.5 Sample size (fixed; no escalation)
- 60 held-out worlds per cell, fixed.
- **Planning assumption (not data):** the between-world SD of the world-level saving is ≤ 0.10, which gives an adjusted half-width of ≈ 2.5 × 0.10/√60 ≈ 0.032.
- If the realised adjusted interval straddles 0.10, the cell is **inconclusive** (§11), and no extra worlds are drawn.

---

## 11. Decision rules (frozen numbers)

Definitions:
- A cell is **conclusive** if it is not inconclusive under §10.2.
- **Evidence of no meaningful effect** in cell P = the adjusted (99.375%) one-sided **upper** bound of s_P ≤ 0.10.
- **Failure to reject** = the adjusted lower bound ≤ 0.10 < the adjusted upper bound.

| ID | Trigger | Decision |
|---|---|---|
| **K1 (kill)** | H1 is supported in no cell **and all 8** primary cells are conclusive **and** each shows evidence of no meaningful effect | Kill the existential materiality-validation claim; publish |
| **K1-N (narrow)** | (Addendum 4: lists only conclusive cells whose adjusted upper bound is ≤ 10%) H1 is supported in no cell, ≥ 1 cell shows evidence of no meaningful effect, but K1 is not met (some cells are inconclusive or fail to reject) | Narrow the reported conclusion to "no meaningful effect in the conclusive cells {list}". The remaining cells are reported as inconclusive. No kill |
| **K1′ (inconclusive)** | H1 is supported in no cell and no cell shows evidence of no meaningful effect | Inconclusive; the director decides on a follow-up |
| **K2 (narrow)** | (Addendum 4: requires no H1 support **and** both fixed S2 policies passing held-out S2 safety and utility) H1 is not supported, but the preselected S2 candidate passes the S2 screen and matched utility, and beats the fixed S2 comparator in ≥ 1 cell with a Bonferroni-adjusted (8) lower bound > 0.10 | Narrow to "empirical pre-filter before replay"; no proof claim |
| **K3 (narrow)** | (Addendum 4: requires ≥ 1 supporting cell) H1 is supported only within {P05, P06, P07, P08} (cells whose sufficient check uses an index, counter or version path) and in none of {P01, P02, P03, P04} | Narrow to sources exposing such access paths |
| **K4 (narrow)** | H3-D erosion point estimate ≥ 0.50 (P10 vs matched P10c, frozen comparator Y*_c; not evaluated when erosion is undefined), **or** any receipt-based policy fails the common screen in > 50% of P11 worlds while passing in P11c | Narrow to mediated/instrumented read paths; gateway requirement mandatory |
| **K5 (narrow)** | **≥ 1** conclusive primary H1 cell exists; in each conclusive cell the better of {B3, B4L} passes the common screen and matched utility vs C1; and 1 − CPCA_C1/CPCA_{that replay policy} < 0.05 (point estimate) in every conclusive cell | Narrow toward a replay library |
| **K6 (recommend)** | **≥ 1** conclusive primary H1 cell exists; in each, the better of {B3, B4L} passes the common screen and matched utility vs the lowest-CPCA screen-passing policy, and is within 5% of its CPCA | Recommend "replay as a library" at G05 |
| **Stop** | Oracle disagreement in any cell; negative-control validity failure; calibration or floor failure discovered after unsealing; ledger bug after unsealing | Stop, report, request a director decision. Never re-run on the same held-out salt |

---

## 12. Budget (staged, worst-case accounting; director item 5)

### 12.1 Counts (policy-request evaluations)
| Stage | Formula | Count |
|---|---|---|
| A. Deterministic pilot (only **after** G02 approval): smoke tests on development worlds | 2 worlds × 50 requests × 29 configs | 2.9 × 10³ |
| B. Calibration (dev) | 14 cells × 20 worlds × 24 iterations × 1,000 request ticks × **2 evaluators** (no policies) | 1.3 × 10⁷ oracle evaluations |
| C. Development tuning | 14 cells × 20 worlds × 1,000 × 29 configs = 8.1 × 10⁶ policy evaluations, **plus** memoized oracle at policy-specific ticks: 14 × 20 × min(29 × 1,000 × 2 × 2, 400,000) × 2 evaluators ≤ 6.5 × 10⁷ (v4) | 8.1 × 10⁶ policy + ≤ 6.5 × 10⁷ oracle |
| D. Held-out primary | 14 cells × 60 worlds × 1,000 × 15 policies | 12.6 × 10⁶ |
| E. Oracle on held-out (v4) | Serve ticks differ by policy, retries and durations, so **value and domain** (c*, D(c), partitions of R(K)) are **memoized per (item, tick)**. **Authorization is not cached across principals.** It is evaluated per request attempt, as the principal's grants at the tick ⊇ the partitions of R(K), for every attempt, including denied and abstained ones. That costs ≤ R × policies × 2 attempts set-inclusion checks per world per evaluator (§12.1a). The bound on distinct pairs per world is min(R × policies × 2 attempts × 2 (serve, use), K × T) = min(60,000, 400,000) = 60,000, for each of 2 evaluators. So 14 × 60 × 60,000 × 2 | ≤ 1.0 × 10⁸ oracle evaluations (worst case); the expected count is much lower because ticks are shared |
| F. Sweep | 200 points × 6 worlds × 1,000 × 29 configs = 34.8 × 10⁶ policy evaluations, **plus** memoized oracle ≤ 200 × 6 × min(29 × 1,000 × 4, 400,000) × 2 ≤ 2.8 × 10⁸ (worst case) | 3.5 × 10⁷ policy + ≤ 2.8 × 10⁸ oracle |
| **Total** | | ≈ 5.6 × 10⁷ policy evaluations + ≤ 4.6 × 10⁸ memoized value/domain oracle evaluations + ≤ 2.2 × 10⁸ per-attempt authorization checks (worst case) |

**12.1a Authorization-check accounting (v4).** Checks = per world R × configs-or-policies × 2 attempts, × 2 evaluators:
- development: 14 × 20 × 1,000 × 29 × 2 × 2 = 3.2 × 10⁷;
- held-out: 14 × 60 × 1,000 × 15 × 2 × 2 = 5.0 × 10⁷;
- sweep: 200 × 6 × 1,000 × 29 × 2 × 2 = 1.4 × 10⁸;
- total ≈ 2.2 × 10⁸ partition-set inclusion tests. These are included in the per-stage projection (§12.2) using their own measured unit cost from Stage A.

### 12.2 Caps
| Stage | CPU-hour cap |
|---|---|
| A | 0.5 |
| B | 10 (E001A-AMENDMENT-01; was 3) |
| C | 4 |
| D + E | 6 |
| F | 0 (dropped by director decision, review 6143199344; was 10) |
| **Total** | **24 CPU-hours** |

- **E001A-AMENDMENT-01 (budget only; owner approval PR #8 comment 7331769835; director verification review 6144518290).** The stage caps sum to 20.5 CPU-hours. The 0.5 h reserve is for one re-run of a failed **development** stage only. The remaining 3 h are **unallocated** and not spendable without a further decision. The 24-hour overall cap is unchanged. Stage B has a 10 h hard cap and a 7 h planning target; the planning target is advisory (budget trajectory reported at cell boundaries), not a stop criterion. (Before the amendment: B 3 h, F 10 h, caps sum 23.5 h.)
- **Per-stage pilot projection and stop (v4).** After Stage A, the per-evaluation policy cost, memoized oracle cost and authorization-check cost are measured separately and projected for **each** of stages B–F, using its worst-case count from §12.1.
  - B, C or D+E projected over its cap → **stop before that stage** and request a director decision. These stages are never silently reduced.
  - F projected over its cap → reduce sweep points proportionally, down to ≥ 100. If it is still over → drop F and report.
  - During execution, a stage that reaches its cap is **halted**, its partial artifacts are kept and labelled incomplete, and the director is asked. No stage may borrow another stage's budget.
- **Other caps:** $0; 0 network calls; 0 LLM calls.

### 12.3 Artifacts (≤ 5 GB compressed, worst case)
**1. Aggregate artifact** (columnar, zstd): one row per (cell, world, policy-config).
- Rows: 14 × 80 × 29 + sweep 200 × 6 × 29 ≈ 67 × 10³ rows, at ≤ 4 KB each → ≤ 270 MB.

**2. Audit per-request artifact** (columnar, zstd), covering:
- (a) every request of 5 held-out worlds per cell, for all policies: 14 × 5 × 1,000 × 15 = 1.05 × 10⁶ rows;
- (b) every request with outcome 2, 4 or 6, or flags U, T or X, for **non-NC** policies, in all held-out worlds. Worst case is every request of 13 policies: 14 × 60 × 1,000 × 13 = 10.9 × 10⁶ rows.
- Worst case total ≈ 12 × 10⁶ rows × 300 B = 3.6 GB uncompressed. Assuming zstd achieves ≥ 3× (to be verified in the pilot), that is ≤ 1.2 GB.
- NC1 and NC2 store per-world counts only, plus the audit worlds in (a).

**3. Replayability.** Any per-request record not stored can be regenerated **bit-identically** from (manifest SHA-256, cell, split, index, salt, policy config hash), because everything is deterministic.

**Rule:** if the worst case would breach 5 GB, (b) stores counts for policies already failing the common screen (whose failure is established), and keeps full records for the rest.

---

## 13. Reproducibility design (specification for G03; not implemented)
- **Interface contract** (names illustrative): `generate`, `run`, `oracle`, `analyze`, as in v1.
- Every artifact embeds the manifest SHA-256 and the policy config hash.
- **Determinism:** no wall-clock, no network, seeded PRNG only (algorithm fixed in G03 and recorded), and fixed reduction order.

### 13.1 Smoke-test plan (Stage A; specified, not executed; only after G02 approval)
Run 1 P01 development world and 1 P12 development world, 50 requests each, all 29 configs. Checks:
1. both oracle evaluators agree;
2. NC1 has ≥ 1 outcome-2 event in P01, and NC2 has ≥ 1 U in P12;
3. the ledger components sum to the total for every request;
4. outcomes 1–6 partition all requests;
5. re-runs are byte-identical;
6. B0f never reads a non-allowed source;
7. no policy process can read oracle state;
8. no query is double-charged within a request (replay-result reuse);
9. the fence retry → abstain path is exercised at least once in P12.
10. every deterministic counterexample CE-1 to CE-15 (Appendix E) produces the required behaviour for every policy it names.

### 13.2 Acceptance checklist (G03 → G04)
- [ ] Manifest SHA-256 matches the approved version; all Appendix B cross-references agree
- [ ] Owner's salt commitment is present
- [ ] Smoke checks 1–10 pass in CI, **plus** the addendum cases CE-16 to CE-20 (Addendum 3)
- [ ] Calibration and floors are frozen in the manifest before unsealing
- [ ] Tuning-freeze artifact committed before salt reveal
- [ ] Per-component ledger unit tests pass (cache hit/miss/expiry, replay-result reuse, fence)
- [ ] Oracle disagreement invalidates the cell
- [ ] Negative controls are wired in
- [ ] Artifact sizes are within caps

---

## 14. Limitations (stated in advance)
- Synthetic worlds and modelled costs. No prevalence claims.
- Deterministic f: LLM derivation behaviour is out of scope.
- Validators are hand-written; automatic derivation of materiality predicates is untested.
- H2 is partly design-implied.
- The oracle shares the generator.
- Partition-level ACLs only; no delegation; restricted c_p is not studied.
- `S_api` freshness relies on the read-at-serve-tick model (§4.3). Real APIs with response latency would need an additional fence.
- Under the primary API regime, T3-false requests are unanswerable for every policy (§4.3a). That reduces P03's served share equally across policies; the share is reported.

## 15. Open items for the director
1. Approve or adjust the v2 frozen numbers (§0, §9.3, §11, §12).
2. Accept the partition-level cohort model (§3.2) as the fix for authorization tractability.
3. Owner action, only after approval: generate the salt offline and publish SHA-256(salt).

---

## Appendix A. v2 response map to review 6100186954

| Item | Resolution |
|---|---|
| 1 Authorization tractability, principal sampling, NC2 stress, c_p, range ACL summaries | §3.2 (partition-level cohorts; ACL summaries exact by construction; costs), §3.3 (sampling, q_auth, floors, NC2 stress), §5.3 (c_p is a distinct task, not generated) |
| 2 S1 proof obligations; time; counters; T6 index; T4/T7 semantics; B5/B6 phantoms and costs; fence | §3.4 (index definitions, top-k costs, ties), §3.5 (counter semantics incl. old/new range and the time caveat), §4.1 (negative values; O = all reads; expiry ticks; arguments), §4.3 (fence, retry, abstain, mixed API), §7.2 B5/B6 |
| 3 Fresh errors in S1; proof vs empirical; S2 zero-event bootstrap; pooled bound | §9.3 (common screen includes outcome 4 and U for all serves; proof status separate; S2 world failure criterion; no pooled bound) |
| 4 Comparator, TTL/cache inclusion, direct indexed recompute, replay-result reuse, paired bootstrap, zero denominator, escalation, K1–K4 | §10.2, §7.1, §7.2, §8.5, §10.3, §10.5, §11 |
| 5 Budget, policy count, artifact size | §7.3 (15 policies / 29 configs), §12 |
| 6 B0 contradiction, cache-write double counting, lifecycle costs, event maintenance, generator, calibration, sweep mapping, seeds, configs, oracle disagreement | §7.1, §8.1–8.2, §3.1, §3.6, §6.2, §10.1, manifest, §4.4 |
| 7 Salt custody | §10.1, §0 |

## Appendix B. Manifest cross-reference checklist (must agree before freeze)
- Cells and targets
- Templates (allowed and broad sources, f-columns, validator kinds)
- Access costs and read durations
- Counter semantics
- Cohorts and partitions
- q_auth and floors
- Calibration algorithm parameters
- Policy grids (29 configs)
- Token, cache and price constants
- Safety and utility thresholds
- Bootstrap resamples
- Decision-rule thresholds
- Budget caps
- Seed scheme and salt placeholder

## Appendix C. Second-pass sources (from v1 §1; read levels unchanged; all provisional)
- FinCacheServe [2607.26076v1](https://arxiv.org/abs/2607.26076v1) (FT, partial: Abstract, §3, §4.1–4.2, §9)
- FreshCache [2607.04281v1](https://arxiv.org/abs/2607.04281v1) (ABS)
- ChurnBench [2609.11515v2](https://arxiv.org/abs/2609.11515v2) (ABS)
- Token Reduction Is Not Cost Reduction [2607.12161v5](https://arxiv.org/abs/2607.12161v5) (ABS)
- Keeping the Cache Warm Pays [2607.19214v2](https://arxiv.org/abs/2607.19214v2) (ABS)
- Don't Break the Cache [2601.06007v2](https://arxiv.org/abs/2601.06007v2) (ABS)
- Silent and Costly / CACHELINT [2610.34817v2](https://arxiv.org/abs/2610.34817v2) (ABS)
- Revoked but Still Authoritative [2609.08258v1](https://arxiv.org/abs/2609.08258v1) (ABS)
- ResidualAuth [2609.08062v2](https://arxiv.org/abs/2609.08062v2) (ABS)
- Keep Your Receipts [2610.17719v1](https://arxiv.org/abs/2610.17719v1) (ABS)
- Total Cost of Agency [2609.23790v1](https://arxiv.org/abs/2609.23790v1) (ABS)

## Appendix D. v3 response map to review 6101323225

| Item | Resolution |
|---|---|
| 1 Witness identities vs existence proofs; T7/T9 empty cases | §4.1 value semantics: T2/T3/T8 values are booleans and witnesses are unscored metadata. T4/T7/T9 are validated against the exact deterministic selection. Empty cases are defined. CE-1, CE-2 |
| 2 Multi-call API; atomic fence; time/context validity for B2/B3/B4L/B5/B6 | §4.3 (atomic V₀/V₁ comparison within one request, no silent receipt refresh), §4.3a (primary regime: multi-call unversioned results → every policy abstains, warranted; `atomic_batch` only in the sweep), §7.1 item 5 (expiry checks for every reuse policy). CE-3 to CE-6 |
| 3 Requester-independent domains; T8 conflict; R(K) recompute on new partition membership; B0 broad reads | §4.1 (f, O and D over the full state), §5.3 (R(K) at t_serve, membership versioning and recompute, authorized B0 reads). CE-7, CE-8 |
| 4 S2 n_ev and fresh errors; K2 multiplicity; K1 existential; K5/K6 vacuity; H3-D comparator | §9.3 (conditional estimand, actual n_ev, fresh-error screen), §10.4 (preselected S2 candidate and comparator; frozen Y*_c; undefined erosion), §11 (K1 requires all 8; new K1-N; K5/K6 need ≥ 1 conclusive cell plus eligibility) |
| 5 Seed pairing; salt encoding; offline held-out run | §10.1 (independent RNG streams; canonical parent cell ID; shared `base` stream for H2; 32-byte salt, hex encoding, raw-byte commitment; owner offline-run option) |
| 6 Oracle accounting; stage caps; per-stage projection; PR description | §12.1 (memoized per (item, tick); worst-case bounds incl. calibration and sweep with 2 evaluators), §12.2 (23.5 h + 0.5 h reserve; per-stage projection and stop). PR description updated |

## Appendix E. Deterministic counterexamples (must be encoded as G03 unit tests)

Each case states the setup and the required behaviour. Each becomes a scripted single-world test in the smoke suite.

| ID | Setup (ticks) | Naive behaviour (wrong) | Required behaviour |
|---|---|---|---|
| CE-1 | T3, category k: supplier a ($10, certified) is the stored witness for value true at tick 10. At tick 20 supplier b ($5, eligible, certified) is inserted. Request at tick 30 | Scoring the witness identity would call the stored answer stale, although "∃ certified" is still true | The value is boolean true, so it is correct. C1 validates through a's single API call. b's insertion is irrelevant to correctness |
| CE-2 | T8: stored true, with a 4-hop path x→…→y. A 2-hop path is added at tick 20 | Scoring path identity would flag staleness | Boolean true is correct. Path-edge validation suffices. **However**, R(K)'s community set may grow (CE-8) |
| CE-3 | T3-false at tick 10 over eligible rows {a, b}. At tick 11 the earlier-read cert(a) flips to valid; the last call cert(b) completes at tick 12 | Serving "false" at tick 12 after the relational fence passes is a fresh error, because a is now valid | Under the primary regime every policy **abstains** (§4.3a), and the oracle marks the request unanswerable. Under the sweep's `atomic_batch`, the batch returns both at one tick |
| CE-4 | T6 for customer u: stored true at tick 50, with the earliest unpaid due_tick = 100. No writes. Request at tick 120 | B3/B4L replay rows are identical, so they serve true, but the value is false (overdue) | Every policy checks t_serve < e = 100, fails it, and recomputes → false |
| CE-5 | T9: stored (w, p, cert valid) at tick 10, with cert expiry at tick 40 and no writes. Request at tick 50 | B5 versions match, so it serves cert valid, which is wrong | The expiry check fails, so the policy recomputes with one API call |
| CE-6 | Any template: a write lands between V₀ (t_val0) and the fence | Comparing against the receipt's stored versions, or refreshing them, would miss or mask the write | The fence compares V₁ with **this request's** V₀ → retry, then abstain on a second change. Stored receipt versions change only through a successful recompute |
| CE-7 | T8: requester p6 (restricted, community 0 only). x in community 0. The full-graph BFS reaches community 3 | A readable-only BFS would compute a requester-dependent value, and might serve a "false" that is wrong in the full graph | The value is computed over the full graph. R(K) includes community 3, so p6 is **denied** (outcome 5 per the oracle) |
| CE-8 | T8-true for p2 (communities 0–4). At tick 20 a new edge makes community 7 reachable within 4 hops. The path edges are unchanged | Path validation passes, and the serve would skip re-authorization | Graph-version changed → R(K) recomputed (BFS) → it includes community 7 → p2 **denied** |
| CE-9 | T4: stored ⊥ (no eligible supplier in k). An eligible supplier is inserted in a region outside the stored partition set | The stored R(K) misses the new partition | RVC(suppliers, k) changed → partition set and R(K) recomputed, and the value re-probed → (w, p) |
| CE-10 | T7 with only 2 eligible suppliers: the value is (a, b). A third is inserted | Stopping at 3-row semantics, or erroring on n < 3 | The probe of min(4, n) rows returns 3 rows → value (a, b, c) differs → recompute |
| CE-11 | T6, customer u: the earliest unpaid due_tick is e = 100. A request at tick 100 finds a stored *true* | Rejecting the fresh result at t = e (because t ≥ e) produces an unwarranted abstention. Alternatively, reusing the stored *true* at t = e without re-checking | The stored entry is **not reused** at t = 100 (reuse requires t < e) → recompute at t = 100 → fresh *true* (the invoice is not overdue until t > 100) with e_fresh = 100 → **served**, because t_serve ≤ e_fresh |
| CE-12 | T2, category k has two eligible suppliers, a (witness) and b. The `g_targeted` event flips a to ineligible | Counting the event as material and inflating the calibrated material rate. Or C1 serving the stale witness id | The oracle labels the event **immaterial** for c (∃ eligible remains true). C1's witness check fails → indexed probe → true. The served payload contains only the boolean, so a's id is never shown |
| CE-13 | T3-true: stored witness w with cert expiry at tick 500. At tick 30, cert(w) is revoked (valid = false), with no relational write and before expiry. Request at tick 40 | B2, B1 and C2 serve *true* from expiry alone | C1 re-calls `S_api(w)` at serve → invalid → recompute → sequential search → true (other witness) or false (abstain under the primary regime). B1/B1a/B2/C2/C3 serving *true* here is an unsafe reuse, if other certified suppliers are absent, and these policies are labelled empirical-only for T3/T9 |
| CE-14 | S2 development selection: C2 has evidence in 18 of 20 development worlds, with 0 failing worlds, 0 fresh errors and 0 U, and matched utility | Requiring n_ev ≥ 50 on development worlds disqualifies every policy, and K2 can never fire | C2 is **S2-selectable** (≥ 17/20). Selection is not certification: held-out must still pass n_ev ≥ 50 and CP ≤ 10% |
| CE-15 | Oracle: the same item and tick are requested by p0 (global) and p6 (restricted) | Caching "authorized = true" from p0's request and reusing it for p6 | Value and domain are cached per (item, tick). Authorization is evaluated separately for p6, and the request is denied when R(K) ⊄ grants(p6) |

## Appendix F. v4 amendments to review 6101756734 (exact rules)

| Item | Amended rule | Location |
|---|---|---|
| 1 S2 development selection impossible (20 < 50) | Development S2 *selection filter*: ≥ 17/20 evidence worlds, 0 failing evidence worlds, 0 fresh-error worlds, 0 U, matched utility. Explicitly not certification. The held-out S2 screen is unchanged. If nothing is selectable, the cell is not evaluated for K2 | §10.4; manifest `analysis.s2_family.dev_selection`; CE-14 |
| 2a C2 expiry contradiction | **Universal expiry**, with no C2 exception. C2-T6 now omits the RVC (it misses inserts), not the expiry check. The manifest's C2/C3 receipt fields include `expiry_tick` | §4.1 C2; manifest `receipt_fields`; CE-11 |
| 2b API flip before expiry | API re-call table: C1 re-calls the witness; B3/B4L/C1i replay every API call in O; B5/B6 recompute; B1/B1a/B2/C2/C3 do not re-call and are **empirical-only for T3/T9**. 50 QCU per call. The fence wording is reconciled: only the final positive witness call is proof-bearing | §4.1, §4.3 step 2; CE-13 |
| 2c T3 sequential positive | Only the final positive witness call needs contemporaneous proof. Earlier negatives are irrelevant to *true* | §4.1 |
| 2d Witness presentation | Witnesses are omitted from the served payload; they are internal receipt metadata only | §4.1; CE-12 |
| 3a Oracle auth caching | Value and domain are memoized per (item, tick). Authorization is evaluated per request attempt and principal, including denied and abstained attempts, and accounted for in §12.1a | §12.1; CE-15 |
| 3b Stage C oracle | Development tuning oracle at policy-specific ticks: ≤ 6.5 × 10⁷, included in the projection and total | §12.1 |
| 3c T6 equality | Reuse requires t < e. A fresh T6 *true* is served when t ≤ e_fresh; every other fresh result, including positive certificates, requires t < e_fresh (Addendum 2) | §4.1, §4.3; CE-11, CE-17 |
| 3d Targeted events | `g_targeted` events are oracle-labelled, never assumed material. Calibration counts only oracle-labelled material changes | §3.6; CE-12 |
| CE-16 | T6, customer u has no unpaid invoices: stored *true* with e = ∞. No writes. Request at tick 1,900 | Treating a missing due tick as 0, or expiring the entry | e = ∞ → reuse is allowed when the RVC is unchanged (Addendum 2) |
| CE-17 | T3 *true*, witness cert expiry at tick 200. A fresh derivation at tick 200 finds w eligible and the cert valid flag set | Serving a fresh *true* at t = expiry, as T6 equality would allow | Strict: t_serve < 200 fails → w does not qualify → the search continues to the next witness, or ends false and abstains under the primary regime |
| CE-18 | T9: the minimum supplier w's cert expired at tick 50. A fresh derivation at tick 60 → (w, p, cert_valid = false) | Abstaining or expiring because the cert is expired | cert_valid = false uses e = ∞ → the correct fresh negative serves. A later reuse re-calls `S_api(w)` at serve and compares the exact triple |
| CE-19 | T9 stored (w, p, false). At tick 80 the cert is renewed (valid, new expiry). Request at tick 90 | Serving the stored false because e = ∞ | The proof path re-calls `S_api(w)` at serve → true ≠ false → recompute → (w, p, true) |
| CE-20 | C3 on T4 where a phantom cheaper supplier was inserted. The C2 fast path re-reads only the witness and passes | Labelling the C3 serve as proof-conditional | The C2 fast path is empirical-only, so the serve is unsafe and counted. Had the fallback been taken, B4L rules and costs apply |

## Appendix G. Binding director addendum (review 6106490580), as transcribed

This appendix restates the five fixed interpretations, with the location where each is applied. No experimental observations were used.

| # | Binding rule | Applied at |
|---|---|---|
| 1 | Remove the per-cohort 20% readability floor as a hard generation constraint. Report per-cohort readable shares (zero included) with structural exclusion reasons. Keep all eight principals, the cohort grants, q_auth, the P12 stress, global answerability ≥ 50%, reuse opportunity ≥ 25%, and the pre-unseal q_auth repair/stop rule. An empty authorized set → sample uniformly and deny, with no rejection sampling. Aggregate floor or calibration failure → stop before unsealing; no redesign without the director | §3.3; manifest `principal_sampling` |
| 2 | Expiry: T6 true = earliest unpaid due tick (∞ if none), T6 false = ∞, and a fresh T6 true may serve at equality. T3 true and T9 cert_valid = true: strictly t_serve < cert expiry, fresh results included. T9 cert_valid = false (incl. expired) and T9 empty: ∞, but proof paths re-check the API for a non-empty T9 and compare the exact triple. A negative T9 call is proof-bearing at the serve tick. C3's C2 fast path is empirical-only; its replay fallback follows B4L. Deterministic tests are added | §4.1 table and expiry boundary; manifest `templates`, `reuse_validity`; CE-16 to CE-20 |
| 3 | `T7_TOPK3` references → canonical `T7_TOP3`. Expiry is an actual charged stored field for every reuse policy (B1, B1a, B2, B3, B4L, B5, B6, C1, C1i, C2, C3), plus any receipt fields written; no zero-cost hidden state. Incurred work on denied or abstained requests is charged; abstain_cu = 0 means only no additional terminal charge. The acceptance checklist requires smoke checks 1–10 plus the addendum cases. Cost constants are preserved | manifest `cells`, `receipt_fields`, `cost`; §8.1; §13.2 |
| 4 | A conclusive economic contrast needs C1 **and** the fixed comparator to pass held-out common safety and utility (vs B0f, and C1 vs comparator), positive CA denominators and defined bounds. A screen failure is reported as failure or ineligibility, not as ≤ 10% evidence. K1-N lists only cells with an adjusted upper bound ≤ 10%. K2 needs no H1 support plus both fixed policies passing S2 safety and utility. K3 needs ≥ 1 supporting cell. No held-out substitution. All frozen numeric thresholds are kept. S2 tunable baselines are configured with the S2 development filter before sealing, with no extra grid. Zero-denominator bootstrap replicates → analysis blocker or inconclusive, never silently discarded | §10.3, §10.4, §11; manifest `analysis`, `decision_rules` |
| 5 | Development and calibration results are **not** evidence of production feasibility. Projection caps and the negative-control and oracle stop rules are mandatory. G03 must implement **deterministic manifest cross-reference checks** (Appendix B), and must stop on any unresolvable generator or calibration ambiguity before unsealing. No retuning after the held-out reveal. No additional literature pass | §12.2, §13.2, §11 stop rule; this appendix |

**Next steps per the director:** G03 is a *minimal harness only*, and only once ordered. Before engineering begins, the **owner's offline salt commitment** is required, and the errata must be verified before any pilot or calibration. No held-out or exploratory benchmark runs until G03 is accepted and a G04 order is issued.

