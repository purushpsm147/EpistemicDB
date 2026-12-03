# P01 reachability diagnostic: PLAN (proposal only; Orders 003-R7/R8/R9, reviews 6164500255 / 6164596925 / 6171595262)

**Status: PROPOSED, NOT AUTHORIZED.** This is an **exploratory diagnostic design, not a confirmatory study** (director, R8). Nothing in this directory has been run. No world was generated under R7, no CPU was charged, and no gate was opened.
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
| D1 | primary threshold | 0.1875 | 16 | 16 | Tests H-a at the Stage B r_mat: the fitted model predicts crossing 0.40 near r_f ≈ 14 (range 6–63); 16 is the lowest grid value above the central prediction that stays on the exact-Poisson sampler path |
| D2 | primary threshold (contrast) | 0 | 16 | 16 | **Spillover contrast** with no targeted events, so `p_material` there comes from f-events only. This is a contrast, **not a proven minimum**: `p_material` need not be monotone in r_mat (R8). It shows whether the f-induced material rate alone is near or above 0.06 at r_f = 16 |
| D3 | secondary | 0.1875 | 16 | 0 | Separates the g_nonf contribution (visible only to T1's O). The protocol orders "set r_nonf = r_f" after the r_f bisection, while the implementation couples them during it. This shows whether reachability depends on that interpretation |
| D4 | secondary | 0.1875 | 4 | 4 | Shape of the response between the observed r_f ≈ 1 and 16 (linear or concave), to check the fitted model. The r_f ≤ 1 neighbourhood is **not** repeated: it is already observed |
| D5 | secondary | 0.1875 | 28 | 28 | Whether the 0.50 centre is approached, at the top of the exact sampler range (λ ≤ 30). Run last; the first point dropped if the cap binds |

Order of evaluation: D1 → D2 → D3 → D4 → D5. The run cap is hard. Points not reached are reported as **not evaluated**, never extrapolated.

## 3. Predeclared diagnostic thresholds and reporting
For every point, the result reports:
- the raw per-world denominators and counts;
- the floors (answerable, reuse opportunity);
- the strata (template, popularity tier);
- the **ratio of totals** and the **world mean** with its 95% t-interval (n = 5, t = 2.776);
- the **joint band status**, whether `p_material` ∈ [0.04, 0.06] and `p_immaterial` ∈ [0.40, 0.60], on both estimators. This is descriptive.

A point is **complete** only if all 5 worlds were measured. Any stop before or during a point (cap, refusal, event bound, oracle disagreement) marks it **incomplete**, with its partial raw counts and the reason. Thresholds on incomplete points are **not evaluated**.

Diagnostic thresholds (complete points only; classified supported, not supported, inconclusive or not evaluated):
- **E1:** `p_immaterial`(D1) ≥ 0.40.
- **E2:** `p_material`(D2) ≤ 0.06.
- **E3:** `p_immaterial`(D2) ≥ 0.40.

**These are diagnostic thresholds only.** Neither E1/E2 nor any other combination establishes reachability of a joint calibration point, impossibility, or eligibility for a formal amendment (R8). They inform the director's decision; they do not make it.

Inference limits:
- five worlds, not twenty;
- a finite fixed grid;
- one r_mat contrast (0 vs 0.1875), which is not a minimum;
- failure is not impossibility, and success is not calibration;
- no claim about the other 13 cells.

## 4. Sampler and generator support for the proposed rates (static review)
- **`rng.poisson`** (`e001a/rng.py:64`) uses Knuth's exact method for λ ≤ 30 and a normal approximation for λ > 30. Every grid rate is ≤ 28, so all draws use the **exact** branch: the event-rate semantics are unchanged. r_f = 64 (the Order 005 memo's example) would switch to the approximation and is therefore **excluded**.
- **Event generators** (`e001a/events.py:213`) are unchanged: one Poisson draw per generator per tick, each event on a uniformly random item.
- **Superlinear costs at high rates** affect cost only, not semantics:
  - `_new_sup_id` and `_new_inv_id` are `max(w.sup) + 1`, O(n) per insert;
  - `_active_rows_sup` sorts a category's rows on every fcol or nonf event, and categories grow with inserts.
- **Expected events per world:** 2000 × (r_mat + r_f + r_nonf), at most about 113,000 (D5). The plan's `max_events_per_world` (140,000) is enforced **during generation**: `World.EVENT_LIMIT` raises in `World.apply` before the event that would exceed it is applied. It is abort-only: no event is altered, skipped or reordered, and the default `None` leaves calibration and every stage unchanged. The over-limit world is never measured, and the point is marked incomplete (unit-tested).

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

**Hard limits, enforced in the code** (R8 corrections; external controls mandatory):
- **Workload:**
  - the event bound during generation (above);
  - a run CPU cap of 600 s covering all attempts and overhead (`DiagRun.remaining()` = min(B remaining, cap − run CPU));
  - the SIGXCPU guard, armed at that value;
  - `check()` before and after every world.

  The cap stops the run **without halting stage B** (`DiagnosticCapReached` is not a `BudgetExceeded`). The superlinear cost risk is bounded by these external limits, not by the unverified estimate.
- **External controls, verified at start by `diag_preflight` in addition to `budget.preflight`:**
  - the watchdog wall and grace are exactly the plan's 540 s and 5 s;
  - wall + grace + 30 s finalization ≤ 600;
  - one CPU affinity;
  - the process is the watchdog's direct child in its own session.
- **Local artifact cap:** the plan's `artifact_cap_bytes` (1 MB), cumulative over every file the run writes, through `DiagRun.write`. 16 KB is reserved for failure metadata. `DiagRun.mark_incomplete` writes bounded metadata (reason truncated to 2 KB, list truncated) inside that reserve. Exceeding the cap raises `DiagnosticArtifactCap`, which does not halt B. The global cumulative artifact cap still applies.
- **Activation preflight** (`require_authority` + `activation_check`):
  - HEAD must be a single-parent commit whose parent is exactly the gate's `reviewed_head`;
  - that commit changes **only** `harness/STAGE_GATES.json`;
  - the working tree is clean (ledger lock file excepted);
  - **no other gate** is open (exclusive);
  - the dedicated `B_diagnostic_P01` entry binds exactly the manifest, code and plan SHA-256, `diagnostic_review_id`, the `authorized_by` URL and the reviewed head;
  - the `B_calibration` gate is not accepted.
- **Single use:** checked under the ledger lock **before** the run's entry is created (`StageRun(precheck=...)`). Any ledger entry with cell `P01-diagnostic` or the same authority URL refuses, so a replay of the same authorization, or a second diagnostic under another authority, is refused. The run's entry records `cell`, `authority` and outcome (`diagnostic_started`, then `diagnostic_complete` / `diagnostic_stopped` / `aborted`).
- **Ledger:**
  - the canonical ledger only (an alternate ledger is refused);
  - stage `B_calibration`, within the remaining B cap (35,738 s);
  - never a successful cell in the trajectory;
  - the external watchdog charge is reconciled before any later invocation (enforced under the lock);
  - the reserve and the 3 unallocated hours are never used.
- **Stop rules:**
  - any oracle A/B disagreement;
  - the run, B or total cap;
  - the event bound;
  - the local artifact cap;
  - a missing or unreconciled prior charge;
  - any authority, activation or binding mismatch.

  There are no reruns, retries or points outside the grid. Partial results are written and labelled.
- **Evidence preservation:** a separate output directory (proposed `harness/artifacts/diagnostic_P01_<date>/`). The Stage A FAIL, the Stage B STOP, the ledger prefix and the archived activation records are unchanged.

## 5a. Evidence durability and refusal order (Order 003-R9)
- **Per-world checkpoint:** after **every completed world**, the runner atomically rewrites `P01_diagnostic_progress.json` (temp file, fsync, `os.replace`). It holds every completed world so far: point id, world index, raw counts, floors, strata and event count, plus `last_completed`. The writes count against the local cap (with failure-metadata and control reserves) and the global cumulative cap, and are checkpointed into the ledger entry's bytes.
- **Interruption:** an external watchdog kill, a child budget exception, an artifact-cap exception or any uncaught error leaves the **last valid checkpoint**, never a torn file. `P01_diagnostic_result.json` is written only when the run reaches its own end (complete, or a caught stop). *Progress file without a result file* therefore means external termination or an uncaught failure. Unfinished points stay marked incomplete, and their thresholds are not evaluated.
- **Zero denominators:** a point is complete only if all 5 worlds were measured **and every world has at least one interval**. Zero-interval worlds are listed (`zero_interval_worlds`), and such a point is never classified.
- **Fresh output directory:** `--out` must not exist, or may contain only `controls/watchdog.json.runid`, which the watchdog writes before the child starts. The watchdog report must be `<out>/controls/watchdog.json`. Its bytes and the run-id file are charged up front through a fixed 16 KB control reserve, in both local and ledger accounting.
- **Refusal order:** the authority checks, the fresh output directory, the watchdog-report location, the exact external controls and `budget.preflight` all run **before** the run's ledger entry is created (`preflight_before_entry`). A refusal there leaves the ledger untouched. Single use is still enforced under the ledger lock when the entry is created.

## 6. Static amendment and stop decision matrix (R8; director decides; no implementation)
| Situation | Evidence status | Admissible next decisions | Not admissible |
|---|---|---|---|
| Diagnostic not authorized | Stage B STOP (P01, 0/14); static memo | Stop or narrow E001a; or a formal amendment proposal on the existing evidence alone, acknowledging that it is weaker | Rerunning P01 or any cell; changing targets |
| Diagnostic stopped or incomplete (cap, event bound, artifact cap, oracle disagreement) | Partial raw counts; thresholds not evaluated | Stop or narrow; or a director-decided re-plan (a new authorization) | Treating partial points as threshold evidence; automatic retries |
| E1 not supported (D1 complete) | `p_immaterial` < 0.40 throughout its interval at r_f = 16, r_mat = 0.1875 | Stop or narrow E001a; or a scientific redesign proposal (generator or targets) under formal approval | Claiming impossibility beyond the tested rates |
| E1 supported, E2 not supported | f-events alone push `p_material` above 0.06 at r_f = 16 (contrast) | Stop or narrow; or a redesign proposal addressing spillover (formal approval) | Claiming joint infeasibility beyond the grid; relaxing the P01 targets post hoc |
| E1 and E2 supported (with or without E3) | Separate band reachability plausible at r_f ≈ 16; no joint point demonstrated | A **formal amendment proposal**: a predeclared r_f search interval (for example bracket expansion with counted iterations) for **all 14 cells**, r_nonf coupling made explicit, Stage B restarted from P01, original STOP preserved, budget re-projected | Treating the diagnostic as calibration; writing `calibrated_rates`; applying the amendment to P01 only |
| Any result | — | Preserve all evidence; a new owner or director approval for any scientific change | Changing manifest targets, measurement or generator semantics without formal approval |
