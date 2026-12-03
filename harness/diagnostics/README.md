# P01 reachability diagnostic: PLAN (proposal only; Order 003-R7, review 6164500255)

**Status: PROPOSED, NOT AUTHORIZED.** Nothing in this directory has been run. No world was generated under R7, no CPU was charged, and no gate was opened.
- **Machine-readable plan:** `P01_REACHABILITY_PLAN.json`. Its SHA-256 is bound by the runner.
- **Runner:** `harness/e001a/diagnostic.py`, invoked as `python -m e001a.cli diagnose-p01 --out <dir>` under `taskset`, `ulimit -f 65536` and `e001a.watchdog 540 5`.
- **Tests:** `harness/tests/test_diag.py`.

## 1. Question and scope
The Stage B P01 trace (`artifacts/stageB_2026-12-03`) observed `p_immaterial` between 0.177 and 0.213 over r_f ∈ [0, 0.99976] at r_mat = 0.1875. No point lay in the target band [0.40, 0.60]. The Order 005 memo hypothesised two causes: the [0, 1] bisection interval, and a small sensitivity driven by short Zipf intervals. It also flagged a possible material spillover at high r_f.

This diagnostic asks only:
- (a) whether `p_immaterial` reaches the band at a predeclared higher r_f;
- (b) whether `p_material` can stay at or below the band's upper edge there.

It is **diagnostic evidence, never calibration**:
- no bisection, no adaptive point, no target or measurement change;
- no `calibrated_rates` output, no manifest or protocol change;
- the frozen calibration procedure is not altered.

Any search beyond [0, 1] in calibration itself would be a **proposed amendment** requiring formal approval (director, R7).

## 2. Fixed grid (all on dev worlds 0–4 of the calibration's 20; same split and salt; no other seeds)
| id | role | r_mat | r_f | r_nonf | why this point is needed |
|---|---|---|---|---|---|
| D1 | confirmatory | 0.1875 | 16 | 16 | Tests H-a at the Stage B r_mat: the fitted model predicts crossing 0.40 near r_f ≈ 14 (range 6–63); 16 is the lowest grid value above the central prediction that stays on the exact-Poisson sampler path |
| D2 | confirmatory | 0 | 16 | 16 | The **spillover floor**: with no targeted events, `p_material` comes only from f-events. If it exceeds 0.06 at r_f = 16, no r_mat ≥ 0 can bring `p_material` into band at that r_f. Also gives the r_mat = 0 lower bound of `p_immaterial` |
| D3 | exploratory | 0.1875 | 16 | 0 | Separates the g_nonf contribution (visible only to T1's O). The protocol orders "set r_nonf = r_f" after the r_f bisection, while the implementation couples them during it. This shows whether reachability depends on that interpretation |
| D4 | exploratory | 0.1875 | 4 | 4 | Shape of the response between the observed r_f ≈ 1 and 16 (linear or concave), to check the fitted model. The r_f ≤ 1 neighbourhood is **not** repeated: it is already observed |
| D5 | exploratory | 0.1875 | 28 | 28 | Whether the 0.50 centre is approached, at the top of the exact sampler range (λ ≤ 30). Run last; the first point dropped if the cap binds |

Order of evaluation: D1 → D2 → D3 → D4 → D5. The run cap is hard. Points not reached are reported as **not evaluated**, never extrapolated.

## 3. Predeclared endpoints and interpretation
World-level estimates use the per-world ratio. The 95% two-sided interval is a t-interval with n = 5 and 4 df (t = 2.776). Each endpoint is classified as **supported** (whole interval on the claimed side), **not supported** (whole interval on the other side) or **inconclusive**.
- **E1 (confirmatory):** `p_immaterial`(D1) ≥ 0.40.
- **E2 (confirmatory):** `p_material`(D2) ≤ 0.06.
- **E3 (confirmatory, joint corner):** `p_immaterial`(D2) ≥ 0.40.

Exploratory (reported, never used to claim reachability): D3–D5, the strata by template and popularity tier, the agreement with the Order 005 fitted model, and pooled-ratio estimates.

How the results would be read (no post-hoc relabelling):

| E1 | E2 | Reading |
|---|---|---|
| supported | supported | Reachability of each target band separately is **plausible** at r_f ≈ 16. Joint calibration would still need a formally approved amended procedure, and a joint point is **not** demonstrated |
| supported | not supported | At r_f = 16 the f-events alone push `p_material` above band, so joint feasibility **at that rate** is contradicted. This does not establish global infeasibility (a finite grid) |
| not supported | any | `p_immaterial` stays below 0.40 at r_f = 16. This supports a low-sensitivity design limit **at tested rates** only |
| inconclusive | any | No claim. Not resolved by more runs under this plan |

Inference limits:
- five worlds, not twenty;
- a finite fixed grid;
- one r_mat contrast (0 vs 0.1875);
- failure is not impossibility, and success is not calibration;
- no claim about the other 13 cells.

## 4. Sampler and generator support for the proposed rates (static review)
- **`rng.poisson`** (`e001a/rng.py:64`) uses Knuth's exact method for λ ≤ 30 and a normal approximation for λ > 30. Every grid rate is ≤ 28, so all draws use the **exact** branch: the event-rate semantics are unchanged. r_f = 64 (the Order 005 memo's example) would switch to the approximation and is therefore **excluded**.
- **Event generators** (`e001a/events.py:213`) are unchanged: one Poisson draw per generator per tick, each event on a uniformly random item.
- **Superlinear costs at high rates** affect cost only, not semantics:
  - `_new_sup_id` and `_new_inv_id` are `max(w.sup) + 1`, O(n) per insert;
  - `_active_rows_sup` sorts a category's rows on every fcol or nonf event, and categories grow with inserts.
- **Expected events per world:** 2000 × (r_mat + r_f + r_nonf), at most about 113,000 (D5). The plan's `max_events_per_world` is 140,000, a hard check after generation.

## 5. Resource plan and estimate (static; no measurement under R7)
Measured reference: Stage B P01 took 261.7 CPU-s for 16 runs of 20 worlds, about **0.82 s per world** at about 4,400 events per world.

Conservative per-world model: about 1.9e-4 s per event (treating the whole reference cost as event-proportional), plus the O(n) insert-id and category-sort terms:

| point | events / world | est. s / world | 5 worlds |
|---|---|---|---|
| D1 | ≈ 64,400 | 7–14 | 35–70 |
| D2 | ≈ 64,000 | 7–14 | 35–70 |
| D3 | ≈ 32,400 | 4–8 | 20–40 |
| D4 | ≈ 16,400 | 2–3.5 | 10–18 |
| D5 | ≈ 112,400 | 20–30 | 100–150 |

The total estimate is about 200–350 CPU-s, including about 5 s of start-up and base generation. Even with a ×1.5 uncertainty factor, D1–D4 fit (about 150–300 s); D5 is the first to be cut.

**Hard limits, enforced in the code:**
- **Run CPU cap:** 600 s, covering all attempted runs and overhead, via `DiagRun`. `remaining()` is the minimum of the B remaining budget and (cap − run CPU). The in-process SIGXCPU guard is armed at that value, and `check()` runs before and after every world. Reaching the cap stops the diagnostic **without halting stage B**: it raises `DiagnosticCapReached`, which is not a `BudgetExceeded`.
- **Whole-tree wall time:** watchdog 540 s + 5 s grace. The preflight requires wall + grace + 30 s ≤ remaining. The process is pinned to one CPU, with a 64 MiB file-size limit.
- **Artifacts:** one result JSON (raw per-world denominators and floors, strata, event counts) plus timing, written through `sr.write` under the cumulative artifact cap. Expected under 200 KB; the plan cap is 1 MB.
- **Ledger:** the canonical ledger only (an alternate ledger is refused). Stage `B_calibration`, within the remaining B cap (35,738 s). Cell label `P01-diagnostic`; outcome `diagnostic_complete` or `diagnostic_stopped`. It never counts as a successful cell in the trajectory. The external watchdog charge is reconciled before any later invocation (enforced under the lock). The reserve and the 3 unallocated hours are never used.
- **Authority:** a dedicated gate entry, `B_diagnostic_P01`, in `STAGE_GATES.json`. It must carry `open: true` and exact bindings of the manifest SHA-256, the code SHA-256, the plan SHA-256, `diagnostic_review_id`, the exact `authorized_by` review URL and the 40-hex `reviewed_head`. The `B_calibration` gate is **not** accepted as authority. A missing, partial or mismatched entry refuses (tests).
- **Stop rules:**
  - any oracle A/B disagreement;
  - the run cap, the B cap or the total cap;
  - an event count above the plan maximum;
  - a missing or unreconciled prior charge;
  - a gate or binding mismatch.

  Partial results are written and labelled. There are no reruns or retries, and nothing outside the grid.
- **Evidence preservation:** a separate output directory (proposed `harness/artifacts/diagnostic_P01_<date>/`). The Stage A FAIL, the Stage B STOP and the ledger prefix are unchanged.

## 6. Look-ahead: amendment vs termination criteria (from existing evidence; not implementation)
**Terminate or narrow E001a** (record calibration as failed for this design) if any of the following holds:
- the director declines a diagnostic;
- E1 is not supported, so `p_immaterial` stays below the band at r_f = 16 with r_mat = 0.1875;
- E2 is not supported, so the f-induced `p_material` floor is above 0.06 at the rate needed for E1, and no amendment preserving the scientific question is proposed.

**Consider a formal amendment** (prospective, preregistered, approved before any further calibration) only if E1 and E2 are both supported. Candidate amendments:
- a predeclared search interval for the r_f bisection, for example bracket expansion with counted iterations, applied to all 14 cells;
- the r_nonf coupling made explicit;
- re-running Stage B from the first cell under the amended procedure, with the original STOP preserved.

Any change to targets, measurement or generator semantics would be a scientific redesign with its own approval. The current evidence (one cell, 0/14) does not support relaxing targets.

**Either way:** the original Stage A FAIL and the Stage B STOP stay immutable, and further cells depend on the amendment applying to every cell.
