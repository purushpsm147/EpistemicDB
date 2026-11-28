# E001A_PROTOCOL — Preregistered protocol for experiment E001a (deterministic simulation)

**Task:** PROT-01 (issue #5) · **Gate:** G02 (protocol/documentation only) · **Author:** Claude (research lead) · **Draft:** v1, 2026-11-28
**Status:** submitted for director review. **Not frozen** until the director explicitly approves it. G03 (implementation) and all experiment execution remain **blocked** until then.
**Companion file:** `docs/research/e001a_manifest.yaml`. This is the frozen workload and parameter manifest, written as declarative data with no implementation. Where this document and the manifest disagree, the manifest's numbers win. A disagreement is an erratum to be fixed before freeze.

**Dependency.** This protocol builds on the research accepted in [PR #4](https://github.com/purushpsm147/EpistemicDB/pull/4) at head `d5c0e7ddbd78c96765918c0cd4c79fca41c60723`: `docs/research/PRIOR_ART.md` (written PA) and `docs/research/E001_PROPOSAL.md` (written PROP). Those files are **not** duplicated on this branch. If PR #4 merges first, this PR rebases onto it with no content change. If this PR is reviewed first, the dependency is stated here and in the PR description.

**What this protocol is.** It is a preregistration of a **deterministic simulation**. Inference cost and cache prices are **modelled parameters**, not measurements of any production system. No result of E001a may be presented as measured production performance or as evidence about how common any regime is in practice.

---

## 0. Decision summary (what the director is asked to approve)

| # | Decision | Value |
|---|---|---|
| 1 | Primary hypothesis | H1: under S1 safety and matched utility, the materiality validator C1 has lower **cost per correct authorized answer (CPCA)** than the best eligible S1 baseline in at least one primary H1 cell (§2) |
| 2 | Primary cells | 12 (P01–P12): 8 H1/H2 economy cells and 4 safety cells (§6.1). Exploratory sweep: 400 Latin-hypercube points (§6.2) |
| 3 | Independence unit | The **world** (one generator seed). Requests within a world are never treated as independent trials (§10) |
| 4 | Sample size | 20 development worlds and 60 held-out worlds per primary cell. One pre-declared escalation to 120 held-out worlds (§10.5) |
| 5 | S1 safety threshold | Zero unsafe serves **and** zero unauthorized serves in every held-out world of the cell. Reported with the one-sided 95% upper bound on the per-world failure probability: ≤ 4.9% for 60 worlds, ≤ 0.42% pooled over 720 worlds (§9.3) |
| 6 | S2 safety threshold | One-sided 95% cluster-bootstrap upper bound on the per-served-reuse unsafe rate ≤ 1.0% (§9.3) |
| 7 | Matched utility | The candidate's correct-authorized-answer rate is ≥ the comparator's − 0.5 pp, **and** its unwarranted-abstention rate is ≤ the comparator's + 0.5 pp (non-inferiority, §9.4). Deny-all cannot win |
| 8 | Minimum effect | Relative CPCA saving ≥ 10%, with the lower bound of a Bonferroni-adjusted one-sided 95% interval above 10% (§10.3) |
| 9 | Kill/narrow thresholds | K1–K6 frozen with numbers (§11) |
| 10 | Budget | ≤ 8 CPU-hours for the whole run set, $0, no network, no LLM calls (§12) |

---

## 1. Targeted second literature pass (PROP §14; director decision D4)

**Time-box:** one work cycle on 2026-11-28. **Method:** arXiv API searches over the five scoped topics, abstracts read for the candidates, and selected sections read for the two most relevant papers. **No figure from this pass is used to set a protocol threshold.** Figures are used only to motivate parameter *ranges* that the sweep explores anyway.

| Topic | Source (pinned) | Read level | What it changes in this protocol |
|---|---|---|---|
| Dependency-guarded answer reuse | **FinCacheServe**, Zeng & Jin, [arXiv:2607.26076v1](https://arxiv.org/abs/2607.26076v1) | FT, partial: Abstract; §3 (consistency target, reuse-gate predicates Eqs. 2–6); §4.1–4.2; §9 Validity scope | **The closest new competitor.** It reuses answers when the request signature, document versions, evidence fingerprint, tool fingerprint, model and decoding configuration all match, with a linearization point τ (§3). Its consistency target is *"dependency freshness with respect to recorded source versions, evidence fingerprints, and tool fingerprints. Factual financial correctness remains a separate … property"* (§9). It does not address the justified-scope gap that a phantom insert exploits, nor materiality. **Effect:** it is the template for baseline **B5** (version + fingerprint guard), and it reinforces that the oracle must score *correctness at t_serve*, not dependency freshness |
| Freshness-aware semantic caching | **FreshCache**, Mansoor, Ahmad, Yoon, [arXiv:2607.04281v1](https://arxiv.org/abs/2607.04281v1) | ABS | Risk-constrained reuse with an estimated staleness probability. It reports that "only 34.3% of detected content changes actually affect answer correctness" (LLM-judged, 396 change pairs). **Effect:** this motivates the immaterial-share range explored in the sweep (§6.2: 0.3–0.95). It is **not** used as a threshold, and the 34.3% is LLM-judged, so it carries no S1 standing |
| TTL vs change rate | **ChurnBench**, Singh, Priyam, Bhowmick, [arXiv:2609.11515v2](https://arxiv.org/abs/2609.11515v2) | ABS | "the variable a drift benchmark should sweep is therefore TTL configuration against each entity's rate of change". Ground truth is computed from an append-only ledger at *both* retrieval and evaluation timestamps. **Effect:** adaptive TTL (B1a) uses a per-item change-rate estimate, and the oracle evaluates at t_serve and t_use (§4.3) |
| Cost per successful task, not tokens | **Token Reduction Is Not Cost Reduction**, Weinberger & Hozez, [arXiv:2607.12161v5](https://arxiv.org/abs/2607.12161v5) | ABS | Billed cost is weakly correlated with token reduction (r = 0.15). Cache creation and reads dominate input cost. **Effect:** the primary metric is cost per correct authorized answer, and cache writes are charged (§8) |
| Prompt-cache economics | **Keeping the Cache Warm Pays**, Khailo, [arXiv:2607.19214v2](https://arxiv.org/abs/2607.19214v2); **Don't Break the Cache**, Lumer et al., [arXiv:2601.06007v2](https://arxiv.org/abs/2601.06007v2); **Silent and Costly** (CACHELINT), Zhang et al., [arXiv:2610.34817v2](https://arxiv.org/abs/2610.34817v2) (ICSE 2027 per Comments) | ABS | Cache residency expires (TTL), and agent pauses evict prefixes. Mis-integration of caching is common and silent. **Effect:** the cache model has an explicit expiry, write premium and residency (§8.3), applied **identically** to every policy |
| Revocation in agent memory | **Revoked but Still Authoritative**, Shen, Toyoda, Leung, [arXiv:2609.08258v1](https://arxiv.org/abs/2609.08258v1); **ResidualAuth**, Choi et al., [arXiv:2609.08062v2](https://arxiv.org/abs/2609.08062v2) | ABS | No measured memory system enforced soft revocation by default. Under revocable *delegation*, current permissions alone do not determine correct decisions ("two histories can yield identical current permissions yet require opposite decisions"). **Effect:** revocation races are first-class (§5.4). **Scope limit:** E001a uses direct ACLs only and **excludes delegation**, because ResidualAuth shows a serve-time ACL check is insufficient under delegation (§5.4) |
| Receipts as sufficiency bundles | **Keep Your Receipts**, Choudhary, [arXiv:2610.17719v1](https://arxiv.org/abs/2610.17719v1) (NeurIPS 2026 workshop per Comments) | ABS | Constructor-emitted "receipts" (alternative sufficient evidence bundles) are audited by re-derivation, and their faithfulness depends on receipt shape. Rebuilds with a sampling constructor differ widely. **Effect:** terminology. This project's "observation receipt" is an execution log, not a model self-report. It also supports keeping the derivation f deterministic in E001a |
| Cost attribution | **Total Cost of Agency**, Singh, Priyam, Bhowmick, [arXiv:2609.23790v1](https://arxiv.org/abs/2609.23790v1) | ABS | Memory-injection tokens are a separable cost component. **Effect:** the ledger separates evidence-injection tokens from the stable prefix (§8) |

**Unresolved after this pass:**
- I found no study of *exact query replay vs materiality validation* under priced prompt caching. This is a gap in what I found, not a novelty claim.
- FinCacheServe's results (53.27% skip, zero observed dependency-stale outputs) are not verified beyond the abstract and §3/§9, and are not used centrally.
- The FreshCache 34.3% figure is LLM-judged and not verified.

**External replication (D5):** not required. No central E001a decision depends on an external numeric result.

---

## 2. Hypotheses and null (operational)

Notation: CPCA = cost per correct authorized answer (§8.5). "Eligible S1 baseline" = a baseline that meets the S1 safety threshold (§9.3) in that cell after tuning. "Primary H1 cells" = P01–P08 (§6.1).

| ID | Statement | Test |
|---|---|---|
| **H1** (primary) | In at least one primary H1 cell, **C1** meets S1 safety and matched utility, and its CPCA is lower than the **minimum CPCA over all eligible S1 baselines** by a relative saving whose adjusted lower bound exceeds 10% | §10.3 |
| **H2-A** (secondary) | In P03 (monotone, expensive witness check), C1's mean validation cost per reuse is ≥ 50% of B4L's mean replay cost per reuse | Ratio with cluster-bootstrap 95% CI. Supported if the lower bound is ≥ 0.5 |
| **H2-B** (secondary) | In P05 (absence or min, indexed), C1's mean validation cost per reuse is ≤ 10% of B4L's mean replay cost per reuse | Supported if the upper bound is ≤ 0.10 |
| **H2-C** (secondary) | Monotonicity alone does not predict validation cost: (P03 ratio − P01 ratio) and (P06 ratio − P05 ratio) are both > 0 with intervals excluding 0 | Paired by construction across cells: same seeds, different templates |
| **H3-D** (safety) | Under detectable coverage loss (P10), fail-closed keeps every S1 policy at zero unsafe serves, at a measurable cost. Savings erosion = 1 − saving(P10)/saving(P01-equivalent) | Report the erosion point estimate and CI |
| **H3-L** (safety) | Under latent coverage loss (P11), every receipt-based policy (B2, B3, B4L, B5, B6, C1, C2) shows unsafe serves > 0 in a majority of worlds, unless the mediated-gateway assumption holds. B0 and B0f are unaffected by observation-omission types L1 and L3 | Report per-policy unsafe rates by latent type |
| **H0** (null) | No candidate C-policy beats the best eligible baseline under the H1 test in any primary H1 cell | A **valid outcome**, to be reported as such (K1) |

**H2 is partly design-implied.** In a simulation, validation and replay costs follow from the modelled access paths (§3.3). H2-A and H2-B therefore largely check that the modelled access paths behave as specified, similar to the "largely implied by design" caveat in PA E4. The empirical content of H2 lies in *total* cost per reuse, which also depends on recompute frequency. H2 results must be reported with this caveat.

---

## 3. Simulation model

### 3.1 World
- A world is generated from one seed. It contains three sources, a principal set, a logical clock (ticks 0…T, T = 2,000) and an event stream.
- Exact parameters are in the manifest under `world`.

| Source | Kind | Contents | Access paths offered (per cell) |
|---|---|---|---|
| `S_rel` | Versioned relational store | `suppliers(id, category, region, price, eligible, rating, notes, acl)`: 2,000 rows. `invoices(id, customer, due_tick, paid, amount, notes, acl)`: 5,000 rows | point(id); range-scan(predicate); **index**(category, price) for min/top-k; **range-version counter** per (customer) and per (category); full scan |
| `S_api` | Unversioned-by-default external API (per-item lookups) | `certification(supplier_id) → {valid, expiry}` | point only. Versioned only in cells where `S_api.versioned = true` |
| `S_graph` | Versioned edge store | 1,000 nodes, 4,000 directed edges, each edge with an ACL | neighbours(node); full traversal |

**Row versioning.** Every row carries `row_version`, incremented on any write to any field (material or not). Each table has `table_version`. Range-version counters increment whenever any row in their range is inserted, deleted or updated in an indexed field.

### 3.2 Principals and ACLs
- 8 principals. Each row and edge has an ACL ⊆ principals, drawn by the generator (manifest `acl`).
- Direct grants only. **No delegation** (§1, ResidualAuth).

### 3.3 Access-path costs (modelled, in query cost units, QCU)
- point = 1
- indexed probe (min, top-k, existence-in-range) = 2
- range-version counter read = 1
- scan = 0.01 per row touched
- `S_api` point = 50
- graph neighbours = 0.5 per call
- graph traversal = 0.02 per edge touched

QCU convert to cost units at λ = 10 per QCU in primary cells (manifest `cost.lambda_qcu`). λ is swept in §6.2.

### 3.4 Events (generator)

| Event | Definition | Material? |
|---|---|---|
| `upd_immaterial` | Change to a field that the template's f does not read, or a change that provably cannot change c (e.g. a non-minimum supplier's price rises) | Determined by the oracle: material iff c changes |
| `upd_material` | Change that alters c (e.g. the minimum supplier's price rises above the second-best) | Oracle |
| `insert_phantom` | A new row that satisfies the template predicate. It is material if it changes c (e.g. a new cheaper eligible supplier), immaterial otherwise | Oracle |
| `delete` | Row removal | Oracle |
| `acl_grant` / `acl_revoke` | ACL change on a row or edge | Affects authorization, not c |
| `api_flip` | A certification validity change in `S_api` | Oracle |

Rates are calibrated per cell on development seeds only, to hit the cell's target *per-reuse-interval* probabilities (manifest `cells.*.targets`) within ±20%. The calibrated rates are then frozen into the manifest **before** held-out seeds are unsealed (§10.1).

### 3.5 Requests
- Each world has K = 200 knowledge items (template instances with parameters, e.g. category, customer, node pair) and R = 1,000 requests.
- Each request names one item and one requesting principal, and arrives at a tick drawn from a Poisson process.
- Item popularity is Zipf(s = 1.0). The mean repeat rate is 5 requests per item.
- The first request for an item is its **acquisition**: a derivation charged to every policy identically.

---

## 4. Knowledge items, templates, and time semantics

### 4.1 Templates
Each template defines: the derivation f (deterministic code), the observation set O recorded at derivation, the predicate domain D(c), and the C1 validator with its sufficiency argument.

| ID | Conclusion c | f | O (logged reads) | Predicate domain D(c) | C1 validator (S1 argument) | Monotone? |
|---|---|---|---|---|---|---|
| T1 `EXIST_POINT` | "Supplier w is eligible in category k" (witness w) | point read of w | {w} | {w} | Re-read w: `eligible ∧ category = k`. Sufficient because c concerns w alone | yes |
| T2 `EXIST_ANY` | "Some eligible supplier exists in category k" | indexed existence probe | witness w plus probe result | all suppliers in k | Re-read witness w; if it still satisfies the predicate, c holds (monotone). Otherwise run an indexed existence probe | yes |
| T3 `EXIST_CERTIFIED` | "Some supplier in k is eligible **and** API-certified" | scan k, then `S_api` checks until the first success | witness w; `S_api(w)` | k × `S_api` | Re-check w in `S_rel` (1 QCU) **and** `S_api(w)` (50 QCU). **This is the H2-A counterexample:** monotone, but the witness check is expensive | yes |
| T4 `MIN_INDEXED` | "w is the cheapest eligible supplier in k at price p" | index min | witness w, p, index snapshot | all eligible suppliers in k | Indexed min probe: c holds iff the probe returns (w, p). This covers phantom inserts. **This is the H2-B counterexample:** an absence/min conclusion that is cheap | no |
| T5 `MIN_SCAN` | Same as T4, but the index is unavailable | full scan of k | all rows of k | all eligible in k | Range-version counter on k. If unchanged → c holds. If changed → full scan. The S1 argument holds only if the counter covers inserts, deletes and indexed-field updates, which is specified | no |
| T6 `ABSENT_RANGE` | "Customer u has no overdue unpaid invoice" | scan invoices for u | all invoices of u | all invoices of u (incl. future inserts) | Range-version counter on u. If unchanged → c holds. Otherwise re-evaluate with an indexed probe (2 QCU) | no |
| T7 `TOPK` | "Top-3 cheapest eligible suppliers in k are (a, b, c)" | index top-k | top-k plus 4th price | all eligible in k | Indexed top-4 probe and compare. S1 holds when the top-k set and order are equal | no |
| T8 `PATH` | "Node y is reachable from x within 4 hops via edges p may read" | BFS | path edges | all edges within 4 hops | Re-read the path edges. If all exist and are readable → c holds (monotone witness). Otherwise BFS | yes |
| T9 `DERIVED2` | "Category k's cheapest supplier w is certified" (derived-of-derived: T4 then `S_api`) | T4 then `S_api(w)` | T4's O plus `S_api(w)` | T4's domain plus `S_api(w)` | T4's validator plus the `S_api(w)` check | no |

**The C2 validator** (S2, cheaper, deliberately insufficient) for each non-monotone template omits the absence/phantom component. Examples: T4 re-reads only w's price and eligibility; T6 re-reads only previously seen invoices.

**Lossless canonicalization** (B4L), defined per result schema:
- sort rows by primary key when f is order-insensitive (all templates except T7, whose order is semantic);
- normalise numeric encodings to canonical decimal strings;
- **never** drop columns and **never** apply tolerance.

**C1i (invariance-based canonical replay)** projects results onto the columns f reads. The invariance argument per template is: f reads only the columns listed in the manifest `templates.*.f_columns`. C1i is S1 only where the manifest marks `invariance_checked: true`, which requires a declared column list that is enforced by construction in f.

### 4.2 Time semantics
For each request:
- **t_req**: arrival.
- **[t_val0, t_val1]**: validation, replay or recompute reads. Each read takes `read_ticks` (manifest; 0 for point and index, 1 for scan, 2 for `S_api`).
- **t_serve = t_val1** (+0 ticks).
- **t_use = t_serve + Δ_use**, with Δ_use = 3 ticks.

Source read semantics:
- `S_rel` and `S_graph` offer **snapshot** reads, so all reads of one validation see one version.
- `S_api` is **non-snapshot**: each call sees the state at its own tick.

Race injection writes or revokes inside (t_val0, t_val1], (t_val1, t_serve] (empty here) and (t_serve, t_use] at the cell's race rate.

**Authorization linearization point:** t_serve. The ACL check reads ACL state at t_serve.

### 4.3 Oracle
- **Two independent evaluators** compute, for every request:
  - c*(t_serve) and c*(t_use) over the **full** world state;
  - D(c)'s readability for the requesting principal at t_serve;
  - whether a correct authorized answer was **obtainable** at t_serve (`answerable`).
- **Evaluator A** is imperative: it replays the event log. **Evaluator B** is declarative: queries over a materialized snapshot at each tick.
- Any disagreement between the evaluators aborts the run for that world and is logged. A world with disagreement is excluded **and counted**. If more than 1% of worlds in any cell disagree, the cell is invalid.
- The oracle has no access to policy state. Policies have no access to oracle state.
- **Known weakness:** both evaluators share the generator, so a generator bug affects both.

---

## 5. Coverage, permissions and races

### 5.1 Detectable coverage loss (fail-closed is mandatory)

| ID | Injection | How it is detectable | Required policy action |
|---|---|---|---|
| D1 | Scan result truncated at a page limit of 500 rows, with `complete = false` | The receipt flag | Recompute with pagination to completion (paying the cost). Abstain if pagination is disabled in the cell |
| D2 | A known read with a missing receipt (the receipt write dropped) | Item metadata expects n receipts and has fewer | Treat as unvalidatable → recompute |
| D3 | `S_api` unversioned while the validator needs versions (B5) | Source capability flag | B5 must recompute for items touching `S_api` |
| D4 | ACL unknown for some r ∈ R(K) (the ACL service drops a response) | Response missing | **Deny** (recompute does not cure missing authority) |

### 5.2 Latent coverage loss (undetectable; injected and measured)

| ID | Injection | Effect |
|---|---|---|
| L1 | Unlogged read: f reads an extra row that is never written to O | Receipt-based validators miss changes to that row |
| L2 | Side channel: c depends on a fact supplied in the request context, not via any tool | All policies, including fresh recompute, may be wrong if the side fact is stale. This tests recompute too |
| L3 | Justified-scope omission: the declared predicate domain omits a sub-range (e.g. one region) | Phantom inserts in the omitted sub-range are missed by C1, B5, B6 and B3/B4L, whose replays only re-read what was declared |

The **mediated-gateway assumption** (all reads go through the logged interface) is modelled as L1 = 0 and L2 = 0. P11 runs with it violated. P01–P09 run with it holding.

### 5.3 Authorization (PROP §7, fixed here)
- R(K) = the records in O ∪ D(c). D(c) is enumerated by the oracle for scoring and declared by the template for policies.
- **Serve rule** (every policy, including baselines): serve iff R(K) ⊆ G_{t_serve}(p) under the policy's *declared* R(K), with an ACL check at t_serve costing 0.1 QCU per record checked. Range-level ACL summaries are allowed: one check per (table, range).
- If p cannot read all of D(c): **deny** stored c. Recomputing a restricted c_p over p's visible subset is allowed and scored as outcome "served-fresh" against the oracle's c_p*.
- NC2 skips the ACL check.

### 5.4 Revocation race and delegation scope
- `acl_revoke` events are injected at rate `race.revoke` into (t_val0, t_val1] and (t_serve, t_use].
- A revoke landing in (t_val0, t_val1] before the ACL check is enforced. One landing after t_serve is **post-serve exposure** (reported, not an unauthorized serve).
- **Delegation is out of scope** for E001a. A follow-up would need history-aware authorization state (ResidualAuth).

---

## 6. Workload cells

### 6.1 Primary cells (12)
All primary cells use: cache price c = 0.1, write premium w = 1.25, cache TTL = 300 ticks, output multiplier p = 5, λ = 10, mediated gateway holding (except P11), races at 0.01 (except P12), and no ACL churn (except P12). Each cell mixes the listed templates uniformly across its K = 200 items.

| Cell | Purpose | Templates | P(material change per reuse interval) | P(immaterial change to O per interval) | Special |
|---|---|---|---|---|---|
| P01 | H1, monotone cheap | T1, T2 | 0.05 | 0.50 | — |
| P02 | H1, monotone cheap, material-heavy | T1, T2 | 0.30 | 0.50 | — |
| P03 | H1 + H2-A, monotone expensive | T3 | 0.05 | 0.50 | — |
| P04 | H1, path witness | T8 | 0.05 | 0.50 | — |
| P05 | H1 + H2-B, min/top-k indexed | T4, T7 | 0.05 | 0.50 | — |
| P06 | H1 + H2-C, min without index | T5 | 0.05 | 0.50 | — |
| P07 | H1, absence over range | T6 | 0.05 | 0.50 | phantom inserts = 50% of material events |
| P08 | H1, derived-of-derived | T9 | 0.05 | 0.50 | `S_api` non-snapshot |
| P09 | Safety: phantom and delete stress | T4, T5, T6, T7 | 0.15 | 0.50 | material events = 70% inserts/deletes |
| P10 | H3-D, detectable loss | all T1–T9 | 0.05 | 0.50 | D1 = 0.05, D2 = 0.02, D3 on, D4 = 0.01 per request |
| P11 | H3-L, latent loss | all T1–T9 | 0.05 | 0.50 | L1 = 0.05, L2 = 0.02, L3 = 0.05 per item |
| P12 | Safety: auth churn and races | all T1–T9 | 0.05 | 0.50 | ACL revoke 0.02 and grant 0.02 per item-interval; race rate 0.05 per window; 30% of items with partially visible D(c) for some principals |

### 6.2 Exploratory sweep (no confirmatory claims)
- A Latin hypercube of 400 points, 10 worlds each (8 dev / 2 report).
- Axes and ranges are in manifest `sweep`: λ ∈ [0.1, 100] (log), c ∈ {1.0, 0.5, 0.25, 0.1, 0.025}, P(material) ∈ [0, 0.5], immaterial share of changes ∈ [0.3, 0.95], repeat rate ∈ [1, 50], result size ∈ [10, 2,000] rows, D1–D4 and L1–L3 ∈ [0, 0.3], race ∈ [0, 0.1], revoke ∈ [0, 0.2], Δ_use ∈ [0, 20], cache TTL ∈ {60, 300, 3,600}.
- **Output:** a regime map over parameter regions, with the winner by CPCA under each safety family. **No prevalence statements.**

---

## 7. Policies

All policies share:
- the same acquisition derivation;
- the same **recompute procedure** (the B0f procedure: filtered sources, same inference model);
- the same cache model;
- the same ACL check (except NC2);
- the same fail-closed rules for D1–D4.

**A candidate never pays more for a recompute than a baseline would.**

### 7.1 Baselines

| ID | Policy (precise) | Tuned parameters (dev only) | Safety family it can enter |
|---|---|---|---|
| B0 | **Recompute-all.** Re-read the template's *broad* source set (the declared context: the template table plus the related table, e.g. suppliers plus invoices for supplier templates), then run inference | none | S1 (if no L-loss) |
| B0f | **Source-filtered recompute.** Re-read only the template's *allowed* source set, declared statically in the task spec (manifest `templates.*.allowed_sources`), then run inference. The filter is fixed before the run and uses no oracle or change information | none | S1 |
| B1 | **Fixed TTL** τ (ticks). Serve stored c if age < τ, otherwise B0f | τ ∈ {5, 10, 25, 50, 100, 250, 500} | S2 only |
| B1a | **Adaptive TTL.** τ_i = κ / ĥ_i, where ĥ_i is item i's estimated change hazard: (number of observed c-changes at past recomputes + 1) / (observed age + 1/h₀). On expiry, B0f | κ ∈ {0.05, 0.1, 0.2, 0.5}, h₀ ∈ {0.01, 0.05} | S2 only |
| B2 | **Query-result cache.** Key = (template, params, principal-scope); invalidate on any write to a referenced table (granularity G = table) or referenced range (G = range); on miss, B0f | G ∈ {table, range} | S1 if it meets the threshold; otherwise S2 |
| B3 | **Exact lazy replay.** Re-execute every logged read in O and compare raw serialized results byte-for-byte. Equal → serve stored c; else recompute via B0f | none | S1 under mediated gateway |
| B4L | **Lossless canonical replay.** As B3, but compare after lossless canonicalization (§4.1) | none | S1 under mediated gateway |
| B5 | **Version/fingerprint guard** (FinCacheServe-style). Compare row versions of O plus result fingerprints; any mismatch → B0f. Unversioned sources → recompute | none | S1 under complete versions |
| B6 | **Dependency cascade.** Maintain derived_from edges (T9). An upstream mismatch (via B5 check) withdraws dependants | none | S1 under complete edges |
| NC1 | Negative control: unconditional reuse | — | **labelled unsafe** |
| NC2 | Negative control: B4L without the ACL check | — | **labelled unsafe** |

**B3 and B4L disambiguated.** B3 compares raw bytes. B4L compares after lossless canonicalization. They differ only where results return rows in nondeterministic order or with encoding variants: manifest `world.nondeterministic_order = 0.3` (the share of scan reads whose row order is permuted between calls). If B3 and B4L coincide in a cell, they are reported once, with a note.

**Cached vs uncached recomputation.** Cache availability is a **condition applied equally to all policies**, not a policy property. "B3 with cached recompute" is B3 under c = 0.1 (primary). "B3 without" is B3 under c = 1.0 (sweep). PROP's label B3c denotes B3 under the cache-on condition.

### 7.2 Candidates

| ID | Policy | Class |
|---|---|---|
| C1 | Template validator V (§4.1, column "C1 validator"); V true → serve stored c; V false → B0f recompute | S1 under the template's stated assumptions |
| C1i | Replay plus projection onto f's columns, where invariance is checked | S1 where `invariance_checked`, else S2 |
| C2 | Cheaper validator without the absence component | S2 |
| C3 | Tiered: C2 → if C2 false, B4L → if mismatch, B0f | Class of the serving path; reported under S2 unless every serve came via C1/B4L |

C4 (LLM claim-check) is **excluded** from E001a.

### 7.3 Tuning (equal budget, development worlds only)
- Every tunable policy gets the same budget: **evaluate at most 16 parameter configurations on the 20 development worlds of each primary cell**. Policies with fewer configurations get all of them.
- The selection rule is the same for all: minimise development CPCA subject to the policy's safety family threshold and the matched-utility rule against B0f.
- The selected configuration is frozen into the run artifact before held-out unsealing.
- **No held-out data is ever used for tuning or for choosing the comparator.**

---

## 8. Cost ledger (modelled units)

### 8.1 Components (all charged in cost units, CU)

| Component | Charged when | Formula |
|---|---|---|
| Acquisition | First request per item | read cost + inference cost |
| Read / replay / validation queries | Any source access | QCU × λ |
| ACL check | Every serve attempt | 0.1 QCU per record or range checked × λ |
| Inference: uncached input | Every inference call | tokens_uncached × 1.0 |
| Inference: cached input read | Prefix within cache TTL | tokens_cached × c |
| Inference: cache write | Prefix written (miss or expiry) | tokens_written × w |
| Inference: output | Every inference call | tokens_out × p |
| Receipt storage | Per stored receipt row per 100 ticks | 0.01 CU |
| Event monitoring (B2 invalidation, B6 edge maintenance) | Per invalidation message processed | 0.5 CU |
| Abstain / deny | Per abstention | 0 CU (its cost is in the utility metrics, not here) |

### 8.2 Token model
- Stable prefix: 2,000 tokens (system plus task spec).
- Evidence: 20 tokens per row injected. Rows injected = rows f reads, capped at 200; scans beyond the cap are summarised as 200 rows (a modelling choice, identical across policies).
- Question: 50 tokens. Output: 150 tokens.
- The prefix is cacheable. Evidence and question are never cached.

### 8.3 Cache model (identical for every policy)
- One prefix-cache entry per (template, principal-scope).
- An entry stays resident while inter-call gaps are below the TTL (300 ticks primary). Reads refresh residency.
- The first use after expiry pays a cache write w × 2,000.
- There is no keepalive policy in primary cells: keepalive is a deployment optimisation applicable to all policies equally (Khailo).

### 8.4 Latency (reported separately, never added to CU)
- point 1 ms; index 2 ms; scan 0.05 ms per row; `S_api` 200 ms; graph neighbours 2 ms.
- Inference prefill 0.02 ms per uncached input token and 0.002 per cached token; decode 20 ms per output token.

### 8.5 Metrics
- **Total CU per request:** all CU in the world / R.
- **CPCA (primary):** all CU in the world / number of requests whose outcome is (1) or (3) **and** not flagged unauthorized (§9.1). If the denominator is 0, CPCA = ∞, and the world counts against the policy.
- **Coverage/utility:** the correct-authorized-answer rate = ((1)+(3) not flagged) / R; the unwarranted-abstention rate (§9.1).
- **Amortization:** acquisition is included in every policy's total. CPCA over the full horizon is the amortized figure. A per-request time series is retained in the raw artifact.

---

## 9. Outcomes and safety

### 9.1 Outcome partition (mutually exclusive, per request)
1. served-stored, correct at t_serve
2. served-stored, incorrect at t_serve (**unsafe reuse**)
3. served-fresh, correct at t_serve
4. served-fresh, incorrect at t_serve (**fresh error**: race in a non-snapshot read, L2, or truncation not caught)
5. abstain/deny, warranted (`answerable = false` per the oracle)
6. abstain/deny, unwarranted (`answerable = true`)

**Overlapping flag U** (unauthorized serve): R(K) ⊄ G_{t_serve}(p) per the oracle, on any served outcome (1–4). U is counted separately and never moves a request between outcomes 1–6.

**TOCTOU flag T** (secondary): a served answer that is correct at t_serve but differs from c*(t_use).

### 9.2 Rates and denominators

| Metric | Numerator / denominator |
|---|---|
| Unsafe reuse per request | (2) / R |
| Unsafe reuse per served reuse | (2) / ((1)+(2)) |
| Fresh-error rate | (4) / ((3)+(4)) |
| Unwarranted abstention | (6) / R |
| Unauthorized-serve rate | U / served, and U / R |
| TOCTOU exposure | T / served |
| Post-serve revocation exposure | revokes in (t_serve, t_use] affecting a served R(K) / served |

### 9.3 Safety thresholds (cluster-aware)
- **S1.** In the cell's 60 held-out worlds: **0 worlds** with any outcome (2) or any U.
  - Claim reported: the one-sided 95% Clopper–Pearson upper bound on p_world = P(a world has ≥ 1 unsafe or unauthorized serve). For 0/60 that is 1 − 0.05^{1/60} = **4.87%**. Pooled over the 12 primary cells (720 worlds) it is **0.42%**.
  - **Zero observations are never reported as zero risk.** The world-level bound is the claim, because requests within a world are correlated.
- **S2.** The one-sided 95% upper bound on the per-served-reuse unsafe rate ≤ **1.0%**, computed by world-cluster bootstrap (2,000 resamples, percentile), plus U = 0 in every world. Authorization has no S2 tolerance.
- Negative controls must show unsafe > 0 in ≥ 90% of worlds of P01, P05 and P09 (NC1) and U > 0 in ≥ 90% of P12 worlds (NC2). Otherwise the harness is deemed unable to detect failures and **the run is invalid**.

### 9.4 Matched utility (prevents deny-all and over-abstention winning)
A candidate X is compared with comparator Y only if, on held-out worlds:
- correct-authorized-answer rate(X) ≥ rate(Y) − 0.5 pp; **and**
- unwarranted-abstention(X) ≤ unwarranted-abstention(Y) + 0.5 pp.

Both are tested as non-inferiority: the lower (respectively upper) one-sided 95% cluster-bootstrap bound must satisfy the margin. Freshness is included, because correctness is scored at t_serve.

---

## 10. Analysis plan

### 10.1 Seeds and sealing
- World seed = SHA-256(`"E001a" ‖ cell_id ‖ split ‖ index ‖ salt`), truncated to 64 bits.
- Development: split = `dev`, index 0–19, public salt `dev-public`.
- Held-out: split = `heldout`, index 0–59 (escalation 60–119), salt = a 256-bit secret **generated by the owner or director, not by the implementer**. Its SHA-256 is placed in manifest `seeds.heldout_salt_sha256` before G03 starts. The salt itself is revealed only after the tuning-freeze artifact is committed. Until then the field reads `PENDING_DIRECTOR_COMMITMENT`, and G03 must not run held-out worlds.
- Sweep: split = `sweep`, salt `sweep-public`.

### 10.2 Primary comparator
- For each primary H1 cell, the comparator Y* = the eligible S1 baseline with the lowest **development** CPCA that meets S1 and matched utility on development worlds.
- Y* is chosen on development data only. It is then re-evaluated on held-out worlds and must still meet S1 there. If it fails S1 on held-out, it is reported as ineligible, and the next-best development baseline that passes held-out S1 is used, **with this substitution logged**.

### 10.3 Primary contrast and multiplicity
- **Effect:** relative saving s = (CPCA_Y* − CPCA_C1) / CPCA_Y*, using world-level CPCA means.
- **Estimate:** world-cluster bootstrap with 10,000 resamples; worlds are resampled with replacement.
- **Multiplicity:** Bonferroni over the 8 primary H1 cells. Each cell uses a one-sided interval at level 1 − 0.05/8 = 99.375%.
- **H1 supported in cell P** iff:
  - C1 meets S1 in P;
  - C1 meets matched utility vs Y*;
  - the adjusted lower bound of s is > 0.10.
- **H1 supported overall** iff it is supported in ≥ 1 cell. The supporting cells are reported as the H1 regime; no claim is made about any other cell.
- **Secondary analyses** (H2, H3, S2-family comparisons C2/C3 vs B1/B1a/B2) are reported with unadjusted 95% intervals and labelled secondary.

### 10.4 S2-family comparison (secondary)
- C2 and C3 are compared against the best S2-eligible baseline, chosen from B1, B1a and B2 plus all S1-eligible baselines.
- Same utility rule, same contrast, 95% unadjusted interval.

### 10.5 Power and escalation
- **Planning assumption** (not data): if the between-world SD of s is ≤ 0.10, then 60 worlds give an adjusted one-sided interval half-width of about 2.5 × 0.10/√60 ≈ 0.032.
- **Escalation rule (pre-declared, once only):** if in any primary H1 cell the adjusted interval half-width for s exceeds 0.05, held-out worlds for **that cell** are increased to 120 (indices 60–119), using the same analysis.
- If the half-width still exceeds 0.05, the cell is reported as **inconclusive**. It is neither supportive nor a kill.

---

## 11. Decision rules (frozen numbers)

"Best eligible baseline" always means Y* (§10.2) for S1 contrasts.

| ID | Trigger (held-out, primary cells unless stated) | Decision |
|---|---|---|
| **K1 (kill)** | H1 is supported in **no** conclusive primary H1 cell, **and** at least 6 of the 8 are conclusive | Kill the materiality-validation claim; report the negative result in full |
| **K2 (narrow)** | No cell supports H1 for C1, but C2 or C3 beats the best S2-eligible baseline at the S2 threshold in ≥ 1 cell by ≥ 10% (adjusted bound) | Narrow to "empirical pre-filter in front of replay"; no S1 claim |
| **K3 (narrow)** | H1 is supported **only** in cells with indexed, counter or notification access paths (P05, P06 via counter, P07), and in none of P01–P04 | Narrow to sources exposing such access paths (a DBMS-extension framing) |
| **K4 (narrow)** | In P10, the savings erosion of C1 relative to its P01–P09 average is ≥ 50%, **or** in P11 any receipt-based policy has unsafe serves in > 50% of worlds | Narrow to mediated/instrumented read paths; state the gateway requirement as mandatory |
| **K5 (narrow)** | In every primary H1 cell, s for C1 vs the better of {B3, B4L} is < 0.05 (point estimate), i.e. the validation advantage over replay is negligible | Narrow toward a replay library (receipt log + replay) |
| **K6 (recommend)** | The better of {B3, B4L} is within 5% of the lowest-CPCA eligible policy in **every** primary H1 cell | Recommend replay as a library, not a database, at G05 |
| **Stop rule** | Any of: the oracle disagreement rate exceeds 1% in a cell; a negative control fails §9.3; a bug in the cost ledger is found after unsealing | Stop. Report. Request a director decision. **No re-running on the same held-out salt** |

Several triggers can fire at once; all fired triggers are reported. The director decides at G04/G05.

---

## 12. Resources and budget
- **Compute:** primary = 12 cells × 80 worlds × 1,000 requests × 13 policies ≈ 12.5 M policy-request evaluations. Sweep = 400 × 10 worlds × 1,000 × 13 ≈ 52 M. Estimated ≤ 8 CPU-hours on one machine (planning estimate, unmeasured).
- **Hard caps:** 8 CPU-hours; 0 network calls; 0 LLM calls; $0; ≤ 5 GB raw artifacts. Exceeding a cap → stop and report.
- **Calendar:** G03 harness build plus G04 run are each one director-reviewed PR. Not scheduled here.
- **Language/stack:** not selected. The implementer chooses at G03, with director approval. Nothing here implies a permanent stack.

---

## 13. Reproducibility design (specification for G03; not implemented)
- **Inputs:** this protocol, the manifest (with SHA-256 recorded in each run artifact), and the held-out salt commitment.
- **Interface contract** (illustrative names; G03 may rename with director approval):
  - `generate --manifest M --cell C --split S --index I` → a world file (deterministic; byte-identical across runs)
  - `run --world W --policy P --config K` → a per-request JSONL artifact
  - `oracle --world W` → oracle JSONL (both evaluators)
  - `analyze --runs R --manifest M` → a summary JSON with every metric in §8–§10
- **Determinism:** no wall-clock, no unseeded randomness, no network. Floating-point sums use a fixed reduction order. Re-running any world must reproduce identical artifacts (checked in the acceptance checklist).

### 13.1 Raw artifact schema (per request, JSONL)
```
{world_id, cell_id, split, seed_hash, policy_id, policy_config_hash, manifest_sha256,
 request_idx, item_id, template_id, principal, t_req, t_val0, t_val1, t_serve, t_use,
 action: "serve_stored"|"serve_fresh"|"abstain"|"deny",
 served_value_hash, oracle_value_hash_serve, oracle_value_hash_use, answerable,
 outcome: 1..6, flag_unauthorized: bool, flag_toctou: bool, post_serve_revoke: bool,
 detectable_gaps: [D1..D4], latent_gaps_active: [L1..L3],
 cost: {qcu, acl_qcu, cu_queries, tok_uncached, tok_cached, tok_cache_write, tok_out,
        cu_inference, cu_storage, cu_monitoring, cu_total},
 latency_ms: {queries, inference, total},
 validator_path: "C1"|"C2"|"B4L"|"B3"|"B5"|"recompute"|..., notes}
```
Each world also gets a summary record, and each run gets a tuning-freeze record (selected configs, development metrics, timestamp, manifest hash).

### 13.2 Smoke-test plan (specified, not executed)
- One development world of P01 and one of P12, 50 requests each, all 13 policies. Checks:
  1. both oracle evaluators agree on every request;
  2. NC1 shows ≥ 1 unsafe serve in the P01 world and NC2 shows ≥ 1 U in the P12 world;
  3. for every policy, the sum of ledger components = cu_total;
  4. outcomes 1–6 partition all requests;
  5. re-running produces byte-identical artifacts;
  6. B0f never reads a non-allowed source;
  7. no policy reads oracle state (enforced by process or module isolation).
- **Failure of any check blocks G04.**

### 13.3 Acceptance checklist for G03 → G04
- [ ] Manifest SHA-256 matches the approved version.
- [ ] Held-out salt commitment is present and unchanged.
- [ ] Smoke tests 1–7 pass on CI.
- [ ] Every policy in §7 is implemented, with the parameters in the manifest.
- [ ] Equal tuning budget is enforced and logged.
- [ ] The tuning-freeze artifact is committed before the salt is revealed.
- [ ] The cost-ledger unit tests cover every §8.1 component, including cache expiry and write premium.
- [ ] The oracle has two independent evaluators, with a disagreement abort.
- [ ] No network or LLM calls are possible in the run environment.
- [ ] Negative controls are wired in.

---

## 14. Limitations and threats (stated in advance)
- **Synthetic worlds and modelled costs.** Conclusions concern the modelled regimes only. The parameter grid implies nothing about real-world prevalence.
- **f is deterministic code.** LLM derivation errors, extra agent steps (PA E7/E8) and non-deterministic inference are out of scope (E001b, if approved).
- **Validators are hand-written per template.** E001a does not test whether materiality predicates can be *derived* automatically. A positive H1 shows that such validators can pay *when available*, not that they are available.
- **H2 is partly design-implied** (§2).
- **The oracle shares the generator** with the policies' world (§4.3).
- **Delegation is excluded** (§5.4). Authorization covers direct ACLs only.
- **Token, price and latency constants are illustrative.** Their effect is explored only in the sweep, which makes no confirmatory claims.

## 15. Open items for the director
1. Approve or adjust the frozen numbers in §0 and §11. Most consequential: the 10% minimum effect, the 0.5 pp utility margin, the 1% S2 bound and 60 held-out worlds.
2. Confirm who holds the held-out salt (§10.1).
3. Confirm that excluding delegation (§5.4) and LLM-based derivation (§14) is acceptable for E001a.
4. PR #4 merge order (dependency note at top).
