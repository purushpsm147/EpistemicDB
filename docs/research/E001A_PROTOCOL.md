# E001A_PROTOCOL — Preregistered protocol for experiment E001a (deterministic simulation)

**Task:** PROT-01 (issue #5) · **Gate:** G02 (protocol/documentation only) · **Author:** Claude (research lead) · **Draft:** v2, 2026-11-29. It responds to the director's G02 review [6100186954](https://github.com/purushpsm147/EpistemicDB/pull/6#pullrequestreview-6100186954) on v1 (`6811686`).

**Status:** submitted for director review. **Not frozen** until the director explicitly approves it. G03 (implementation), any pilot, and all experiment execution remain **blocked** until then.

**Companion file:** `docs/research/e001a_manifest.yaml` (declarative data, no implementation). Where this document and the manifest disagree, the manifest's numbers win, and the disagreement is an erratum to be fixed before freeze. Appendix B lists every cross-reference that must agree.

**Dependency:** the research accepted in [PR #4](https://github.com/purushpsm147/EpistemicDB/pull/4) at head `d5c0e7ddbd78c96765918c0cd4c79fca41c60723` (errata PASS, review 6100186849). That is `docs/research/PRIOR_ART.md` (PA) and `docs/research/E001_PROPOSAL.md` (PROP). Neither is duplicated here.

**Nature of the experiment.** E001a is a deterministic simulation. Inference cost, cache prices, query costs and latencies are **modelled parameters**, not measurements. No E001a result may be presented as measured production performance, or as evidence of how common any regime is.

---

## 0. Decision summary

| # | Decision | v2 value |
|---|---|---|
| 1 | Scope (director-approved in principle) | Direct, partition-level ACLs only; no delegation. Derivation f is deterministic code. Minimum effect 10%. Utility margin 0.5 pp |
| 2 | Primary hypothesis | H1: in ≥ 1 of 8 primary H1 cells, C1 passes the **common safety screen** (§9.3) and matched utility, and its CPCA is lower than the fixed development-selected comparator's, with an adjusted lower bound on relative saving > 10% |
| 3 | Cells | 12 primary (P01–P12) plus 2 matched no-gap controls (P10c, P11c). Exploratory sweep: 200 Latin-hypercube points |
| 4 | Independence unit | The world. Fixed held-out sample of 60 worlds per cell. **No adaptive escalation** |
| 5 | Common safety screen (every policy, every proof class) | 0 held-out worlds with any unsafe reuse (outcome 2), fresh error (outcome 4) or unauthorized serve (U). Reported as the per-cell world-level Clopper–Pearson bound, 4.87% for 0/60. **No pooled cross-cell bound** |
| 6 | S2 screen (secondary family) | World failure criterion: a world fails if its unsafe rate per served reuse exceeds 1%. Pass iff the one-sided 95% CP upper bound on P(world fails) is ≤ 10% (i.e. ≤ 1 failing world of 60), with ≥ 50 evidence worlds, and U = 0 in every world |
| 7 | Proof status | Reported **separately** from the empirical screen: "proof-conditional" (with a written sufficiency argument under stated assumptions) vs "empirical only" |
| 8 | Comparator | Fixed development winner over **all** baselines (any proof status) that pass the screen and utility on development worlds. A held-out failure makes the cell **inconclusive**; there is no substitution |
| 9 | Kill | K1 needs **evidence of no meaningful effect** (adjusted upper bound of saving ≤ 10%), not mere failure to reject |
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
- Draw the requester from A_i with probability q_auth = 0.8, otherwise uniformly from the complement. If the complement is empty, draw from A_i.
- **NC2 stress:** in P12, q_auth = 0.6.
- **Item scope:** items whose D(c) spans more partitions than any cohort covers are not generated. Items are drawn so that each cohort has ≥ 20% of items fully readable.
- **Floors**, checked on development worlds during calibration (§3.6):
  - answerable share ≥ 0.50 of requests;
  - served-reuse opportunity share ≥ 0.25 of requests. An opportunity is a request on an already-acquired item, by an authorized principal, where c*(t_serve) equals the stored c.
- If a floor fails, q_auth is raised in steps of 0.05, up to 0.95, before freeze. If it still fails, the cell is redesigned and reported to the director **before** held-out unsealing.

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
| `g_targeted_material(item)` | Constructs an event that changes c* for a random active item. Examples: raise the current minimum's price above the 2nd; insert a cheaper eligible supplier (phantom); mark an unpaid invoice due before now; delete a path edge; flip a witness's eligibility; flip certification | Always material |
| `g_fcol_random` | Random insert, delete or f-column update within an active item's domain | May or may not be material; the oracle labels it |
| `g_nonf_random` | Random notes/rating update | Never material for any template; changes row_version |

**Calibration algorithm (development seeds only).** For each cell:
1. Bisect a rate scale r_mat on `g_targeted_material` so the measured P(material change per reuse interval) hits `targets.p_material` within ±20%.
2. Then bisect r_f on `g_fcol_random` so the measured P(O changed ∧ c unchanged per interval) hits `targets.p_immaterial` within ±20%.
3. Set r_nonf = r_f.

Each bisection runs ≤ 12 iterations over the 20 development worlds. Final rates are rounded to 3 significant digits and written into the manifest `calibrated_rates` block **before** held-out unsealing. If ±20% is not reached, the cell is reported to the director before unsealing.

### 3.7 Requests
- K = 200 items and R = 1,000 requests per world.
- Zipf(1.0) item popularity; Poisson arrivals over T = 2,000 ticks.
- The first request per item is its acquisition, charged identically to all policies.

---

## 4. Templates, validators and time semantics

### 4.1 Templates and S1 proof obligations
Each conclusion is a **value**: a boolean, a witness id, or a tuple. Validators must handle **both** positive and negative values.

**O = every read executed by the derivation, including failed or negative probes, not only the witness** (director item 2).

| ID | Value c | f (derivation) and O | C1 validator: positive value | C1 validator: negative value | Expiry tick | Monotone in positive value? |
|---|---|---|---|---|---|---|
| T1 `EXIST_POINT` | eligible(w) ∧ category(w) = k ∈ {T, F} | point(w); O = {w} | point(w) | point(w) | — | — |
| T2 `EXIST_ANY` | witness w, or ⊥ | indexed probe (k, eligible = T, LIMIT 1); O = {probe result} | point(w): still eligible ∧ in k ⇒ c holds (existence is monotone). Else indexed probe | indexed probe returns ∅ (or RVC(suppliers, k) unchanged) | — | yes |
| T3 `EXIST_CERTIFIED` | witness w, or ⊥ | scan k; for eligible rows in (price, id) order call `S_api` until the first valid; O = scan rows + **all** `S_api` calls made | point(w) + `S_api(w)` valid at t_serve | **Full re-check:** RVC(suppliers, k) unchanged **and** re-call `S_api` for every eligible row in k (the API is unversioned) | min expiry among the witness's certification | yes |
| T4 `MIN_INDEXED` | (w, p) or ⊥ | indexed probe (k, eligible = T) ordered, LIMIT 1 | indexed probe returns (w, p) | indexed probe returns ∅ | — | no |
| T5 `MIN_SCAN` | (w, p) or ⊥ | scan k (index disabled for this template) | RVC(suppliers, k) unchanged ⇒ c holds. Else re-scan | same | — | no |
| T6 `ABSENT_OVERDUE` | (no unpaid invoice of u with due_tick < t) ∈ {T, F} | scan invoices of u; O = all rows; store e_i = min due_tick among unpaid rows | RVC(invoices, u) unchanged **and** t_serve < e_i ⇒ T holds. Else indexed probe (u, paid = F, due_tick < t_serve) | F: indexed probe returns the same witness invoice, still unpaid | e_i | no (time-dependent) |
| T7 `TOPK3` | ordered (a, b, c) | indexed probe, k + 1 = 4 rows | indexed probe of 4 rows: identical first 3 ⇒ holds | — | — | no |
| T8 `PATH4` | path π, or ⊥ (unreachable within 4 hops via readable edges) | BFS from x ≤ 4 hops over edges the requester may read; O = **all** edges and nodes visited | all edges of π exist ∧ readable ⇒ holds (monotone) | graph-version unchanged ⇒ holds. Else re-run BFS | — | yes |
| T9 `MIN_CERTIFIED` | (w, p, cert) | T4 then `S_api(w)` | T4 positive check + `S_api(w)` at t_serve | T4 negative check | cert expiry | no |

**Written sufficiency arguments** (proof-conditional class), each under assumptions A1–A4:
- A1: mediated gateway (L1 = L2 = 0);
- A2: complete declared domain (L3 = 0);
- A3: counter semantics as in §3.5;
- A4: the fence protocol (§4.3).

The arguments:
- (T1) c depends only on row w.
- (T2+, T3+, T8+) For a monotone existence claim, one still-valid witness implies the claim.
- (T2−, T4, T6, T7) The indexed probe evaluates the exact predicate at the fence version.
- (T5, T8−) The counter or version is unchanged, so no row in the domain changed in an f-column, and no insert or delete occurred.
- (T6 time) The value can change without a write only when t crosses e_i, which is checked.
- (T3−) Every `S_api` input is re-read.

**C2 (S2, deliberately insufficient):**
- T2−/T4/T5/T7: re-read only the stored witness rows (it misses phantoms);
- T6: RVC only, with no expiry check;
- T3−: RVC only, with no API re-check;
- T8−: no check.

**C1i (invariance replay):** B4L restricted to f-columns. Since queries already select only f-columns plus `row_version`, C1i = B4L with `row_version` dropped. Its proof-conditional status comes from f reading f-columns only.

**Lossless canonicalization (B4L):** sort rows by primary key where f is order-insensitive (all except T7); canonical decimal strings; no column drop; no tolerance.

### 4.2 Time semantics
- **t_req:** arrival.
- **Reads:** a validation or recompute executes reads in [t_val0, t_val1]. Read durations: point, index and counter 0 ticks; scan 1; `S_api` 2. **`S_api` calls are issued last.**
- **t_serve:** the tick at which the fence succeeds (§4.3).
- **t_use** = t_serve + Δ_use, with Δ_use = 3.

### 4.3 Fence protocol (all serving paths, all policies; director item 2)
The protocol makes freshness hold at t_serve, not merely at snapshot start.
1. Execute the relational and graph reads as a snapshot transaction at version v₀ (tick t_val0).
2. Execute `S_api` calls, if any. Each returns state at its completion tick.
3. **Fence check at t_serve** (= completion tick of the last read): re-read the counters/versions covering every relational and graph input used. That is the RVCs for the item's domain, or row versions for point-only items, or the graph version. Also re-read the requester's acl_versions for R(K)'s partitions.
4. If everything is unchanged → serve at t_serve. If anything changed → retry once from step 1. If it changes again → **abstain**. Abstention is warranted or unwarranted per the oracle.

**Mixed `S_api` reads:** an `S_api` value is read at its completion tick, and the fence executes at that same tick. A flip landing after t_serve counts toward TOCTOU (t_use), not toward unsafe serving.

The fence costs **1 QCU per counter or version re-read** plus the ACL re-check. It is charged to every policy identically. **A policy that skips the fence is not eligible for proof-conditional status.**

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

### 5.3 Authorization
- **R(K)** = partitions of all records in O ∪ D(c). Here D(c) is the template's declared predicate domain: the category, customer, or the 4-hop neighbourhood's communities, or all communities for T8−.
- **Serve rule:** serve iff the requester can read every partition in R(K) at t_serve (checked inside the fence).
- **Restricted c_p is a distinct task** (director item 1). It is **not** generated in E001a and is never credited as success for c. A requester who lacks R(K) must be denied. That is outcome 5 (warranted) when the oracle confirms.
- **Revocation race (P12):** `acl_revoke` events are injected in (t_val0, t_serve) at rate 0.05 per window. The fence's ACL re-check catches them, triggering retry and then abstain. Revokes in (t_serve, t_use] are post-serve exposure, reported separately.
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

**4. Fail-closed.** D1–D4 rules apply to every policy.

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
| Receipt / validator state write | Acquisition and every recompute, by policies that store receipts (B3, B4L, B5, B6, C1, C1i, C2, C3: their state as listed in manifest `receipt_fields`) | 0.05 CU per stored field. **Validator construction is this charge**: it uses only acquisition results, with no extra queries |
| Stored-value write | All caching policies (B1, B1a, B2) | 0.05 CU per value |
| Storage | Per stored field per 100 ticks | 0.01 CU |
| Validation / replay / fence / ACL queries | Every request that is not a pure recompute | Access costs × λ |
| Recompute queries | On recompute, net of replay-result reuse | Access costs × λ |
| Inference | Every recompute (and every B0/B0f request) | Token charge (§8.2) |
| Invalidation messages (B2) | Per (write, affected cache entry) | 0.5 CU |
| Cascade edge maintenance (B6) | Per edge write | 0.05 CU |
| Abstain / deny | — | 0 CU (counted in the utility metrics) |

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

**S2 screen** (secondary family: C2, C3, B1, B1a and any policy failing the common screen):
- A world **fails** if its unsafe rate per served reuse is > 1%.
- Worlds with zero served reuses are *non-evidence* worlds.
- Pass iff ≥ 50 evidence worlds, ≤ 1 failing world of 60 (CP upper bound 7.66% ≤ 10%), and U = 0 in every world.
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

### 10.1 Seeds and sealing
- seed = `uint64_be(SHA-256(UTF-8("E001a|" + cell_id + "|" + split + "|" + zero-pad(index, 4) + "|" + salt))[0:8])`
- **Development:** split `dev`, indices 0000–0019, salt `dev-public`.
- **Sweep:** split `sweep`, salt `sweep-public`.
- **Held-out:** split `heldout`, indices 0000–0059 (**fixed**), salt = a 256-bit value the **owner generates and keeps offline**.
  - Only SHA-256(salt) is published, in manifest `seeds.heldout.salt_sha256`, before G03 starts. No secret goes in the repo or chat.
  - The owner reveals the salt only after the tuning-freeze artifact is committed. Until then the field reads `PENDING_OWNER_COMMITMENT`.
- **Pairing:** P10c and P11c use the same held-out salt and indices as P10 and P11.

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
- **H1 supported overall** iff it is supported in ≥ 1 cell.

### 10.4 Secondary analyses
- H2 ratios: paired world bootstrap, 95%, unadjusted.
- H3-D erosion = 1 − saving(P10)/saving(P10c), where saving = 1 − CPCA_C1/CPCA_{Y*} computed in each cell on the same seeds.
- H3-L: per-policy screen failures in P11 vs P11c.
- S2-family contrasts (C2, C3 vs the best S2-screen-passing baseline, chosen on development worlds): Bonferroni over 8 cells (consistent with K2).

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
| **K1 (kill)** | H1 is supported in no cell **and** ≥ 6 of 8 cells are conclusive **and** every conclusive cell shows evidence of no meaningful effect | Kill the materiality-validation claim; publish |
| **K1′ (inconclusive)** | H1 is supported in no cell, and the K1 conditions are not met | Report as inconclusive. No kill and no support. The director decides on a follow-up |
| **K2 (narrow)** | H1 is not supported, but C2 or C3 passes the S2 screen and beats the best S2-passing baseline in ≥ 1 cell, with **Bonferroni-adjusted** (8 cells) lower bound > 0.10 | Narrow to "empirical pre-filter before replay"; no proof claim |
| **K3 (narrow)** | H1 is supported only within {P05, P06, P07, P08} (cells whose sufficient check uses an index, counter or version path) and in none of {P01, P02, P03, P04} | Narrow to sources exposing such access paths |
| **K4 (narrow)** | H3-D erosion point estimate ≥ 0.50 (P10 vs matched P10c), **or** any receipt-based policy fails the common screen in > 50% of P11 worlds while passing in P11c | Narrow to mediated/instrumented read paths; gateway requirement mandatory |
| **K5 (narrow)** | In every conclusive primary H1 cell, 1 − CPCA_C1/CPCA_{best of B3, B4L} < 0.05 (point estimate) | Narrow toward a replay library |
| **K6 (recommend)** | The best of {B3, B4L} is within 5% CPCA of the lowest-CPCA screen-passing policy in every conclusive primary H1 cell | Recommend "replay as a library" at G05 |
| **Stop** | Oracle disagreement in any cell; negative-control validity failure; calibration or floor failure discovered after unsealing; ledger bug after unsealing | Stop, report, request a director decision. Never re-run on the same held-out salt |

---

## 12. Budget (staged, worst-case accounting; director item 5)

### 12.1 Counts (policy-request evaluations)
| Stage | Formula | Count |
|---|---|---|
| A. Deterministic pilot (only **after** G02 approval): smoke tests on development worlds | 2 worlds × 50 requests × 29 configs | 2.9 × 10³ |
| B. Calibration (dev) | 14 cells × 20 worlds × 24 bisection iterations × (generation + oracle only, 1,000 requests) | 6.7 × 10⁶ oracle request-evaluations |
| C. Development tuning | 14 cells × 20 worlds × 1,000 × 29 configs | 8.1 × 10⁶ |
| D. Held-out primary | 14 cells × 60 worlds × 1,000 × 15 policies | 12.6 × 10⁶ |
| E. Oracle on held-out | 14 × 60 × 1,000 × 2 evaluators | 1.7 × 10⁶ |
| F. Sweep | 200 points × 6 worlds × 1,000 × 29 configs (dev tuning on 4 worlds; report on 2) | 34.8 × 10⁶ |
| **Total** | | **≈ 64 × 10⁶** evaluations |

### 12.2 Caps
| Stage | CPU-hour cap |
|---|---|
| A | 0.5 |
| B | 3 |
| C | 4 |
| D + E | 6 |
| F | 10 |
| **Total** | **24 CPU-hours** |

- **Pilot projection rule:** after Stage A, the measured per-evaluation time is extrapolated to B–F. If the projection exceeds 24 CPU-hours, the **sweep is reduced first** (to ≥ 100 points). If it still exceeds the cap, stop and request a director decision. Primary cells are never reduced.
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

### 13.2 Acceptance checklist (G03 → G04)
- [ ] Manifest SHA-256 matches the approved version; all Appendix B cross-references agree
- [ ] Owner's salt commitment is present
- [ ] Smoke checks 1–9 pass in CI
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
