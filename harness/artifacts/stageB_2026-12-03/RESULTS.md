# Stage B calibration, Director Order 003-R6 (review 6163092640): STOPPED at the first cell

**Status: STOPPED. DECISION_NEEDED.** Cell P01 returned `failed_r_f_report_to_director`. As the order requires, no further cells were run. B is closed again, the readiness record is archived, and every charge is reconciled. This is a negative calibration finding: it is preserved as is, and nothing was rerun, narrowed or reseeded.

## Activation
| | |
|---|---|
| Reviewed head | `8328d5de3861833cd7902bfb6176fc1968b3c3c7` |
| Activation commit | `be88a1dc4655b0e7e117453c703ed7938b499bbf`. Only `harness/READINESS.json` and `harness/STAGE_GATES.json` changed: B opened, full binding repeated |
| Manifest SHA-256 | `23b81d5933ab211e6d883c18f40c903d852b4cc40bb84056edcef7f3eddf579d` |
| Code SHA-256 (`e001a/*.py`) | `76d4ecbd4f9f0e66bb07dcb224818b051099ace4cf36f44a96ea6d8943099736` |
| Archived activation evidence | `activation/READINESS.json` (moved from `harness/READINESS.json`), `activation/STAGE_GATES.at_activation.json` |

Preconditions verified before activation:
- HEAD equalled the reviewed head, with a clean tree;
- the manifest and code hashes matched;
- the ledger stood at 193.52109 CPU-s with every entry reconciled;
- 188 tests passed;
- no readiness record existed and every gate was closed.

After activation, `gates.require("B_calibration")` and `readiness.require("B_calibration")` passed, and A, C, D and F refused.

## Invocation (one cell, once)
```
TMPDIR=<fresh> taskset -c 2 bash -c "ulimit -f 65536; exec python3 -m e001a.watchdog 7000 5 controls/P01_watchdog.json -- python3 -s -m e001a.cli calibrate --cell P01 --out artifacts/stageB_2026-12-03/P01"
```
- Started 2026-12-03T03:16:01Z and ended 03:20:27Z: 265.1 s wall. The watchdog did not fire. Return code 2 (non-ok status).
- Affinity was `[2]` and `RLIMIT_FSIZE` was 64 MiB. The fresh `TMPDIR` held 0 entries afterwards.
- The per-cell wall limit was 7000 s: the remaining B budget minus grace and finalization, capped at 7000 s by the session's maximum background-command duration. The cap was never approached.
- Controls are in `controls/P01_*`: invocation, stdout, stderr (empty), watchdog report and run-id file.

## Result: P01
P01 is an H1 primary cell and an NC1 fail-screen cell. Templates: T1_EXIST_POINT and T2_EXIST_ANY. Targets: `p_material` 0.05 and `p_immaterial` 0.50, each ±20% (inclusive intervals [0.04, 0.06] and [0.40, 0.60]). The calibration ran on all 20 development worlds with the frozen bound of 12 bisection iterations per step (16 runs used of the 2 × 12 + joint + floor bound).

**Step 1, r_mat, converged.** r_mat = 0.1875 gives `p_material` 0.0506, inside [0.04, 0.06]. Rounded value: 0.188.

| r_mat | p_material | p_immaterial (r_f = 0) |
|---|---|---|
| 0.5 | 0.0868 | 0.272 |
| 0.25 | 0.0609 | 0.201 |
| 0.125 | 0.0354 | 0.139 |
| **0.1875** | **0.0506** | 0.177 |

**Step 2, r_f, FAILED.** It bisected r_f (with r_nonf = r_f) for `p_immaterial` 0.50, holding r_mat at 0.1875. `p_immaterial` saturates near 0.21 while r_f goes from 0.5 to 0.99976. The lower bound 0.40 is never reached in 12 iterations:

| r_f = r_nonf | p_immaterial | p_material |
|---|---|---|
| 0 (from step 1) | 0.177 | 0.0506 |
| 0.5 | 0.193 | 0.0511 |
| 0.75 | 0.200 | 0.0504 |
| 0.875 | 0.207 | 0.0519 |
| 0.9375 | 0.207 | 0.0497 |
| 0.96875 | 0.210 | 0.0481 |
| 0.984375 | 0.212 | 0.0468 |
| 0.9921875 | 0.213 | 0.0483 |
| 0.99609375 | 0.207 | 0.0489 |
| 0.998046875 | 0.208 | 0.0483 |
| 0.9990234375 | 0.205 | 0.0486 |
| 0.99951171875 | 0.207 | 0.0477 |
| 0.999755859375 | 0.208 | 0.0477 |

`answerable_share` 0.8013 and `reuse_opportunity_share` about 0.64 were stable throughout. The full per-run log is in `P01/B_calibration_P01.json`.

**What this shows, an observation and not a causal diagnosis.** At r_mat = 0.1875, the generator's immaterial-change probability per interval ranges only from about 0.18 (r_f = 0) to about 0.21 (r_f → 1). The preregistered P01 target of 0.50 ± 20% is therefore **unreachable inside the generator's rate domain [0, 1]** for this cell's sizes and templates. It is not a tolerance or noise miss. The near-flat response suggests that, beyond r_f ≈ 0.5, the probability is limited by how many immaterial writes per interval can land on the items' domain keys, not by the rate parameter. That mechanism is not established here.

The other 13 cells were not run, so whether their targets are reachable is **unknown**.

**Not applicable here:** the lazy-attribution limitation (P01 is outside the P07/P09 attribution scope), floor and joint checks (not reached), and oracle disagreement (none raised).

## Resources (canonical ledger)
| run_id | cell | outcome | internal | external (watchdog) | charged | bytes |
|---|---|---|---|---|---|---|
| `B_calibration-1796267762036478072-887` | P01 | `failed_r_f_report_to_director` | 261.723 | 261.743 | **261.743 CPU-s** | 7062 |

- **B used:** 261.743 of 36,000 s (0.73%). The B stage is not halted.
- **Total charged:** 455.264 CPU-s. The reserve and the unallocated hours are untouched, and nothing was spent.
- **Trajectory** (`P01/B_trajectory_after_P01.json`; written before the external charge, so it is labelled provisional; reconciled since): 1 attempt, 0 unique successful cells, no mean and no projection.
- For comparison, the conservative projection per cell was about 1,757 s. P01 stopped early at 16 runs.

## Decision needed (director)
The manifest's own rules apply:
- `calibration.on_failure: report_to_director_before_unsealing`;
- `aggregate_floor_or_calibration_failure: stop_before_unsealing_no_redesign_without_director`.

Nothing has been changed. Options for the director, without endorsing any of them:
1. **Formal amendment of the P01 immaterial target**, or of how `p_immaterial` is defined or measured. This is a scientific change and needs formal approval.
2. **Generator redesign**, so that immaterial-change probability can reach the preregistered range. This needs director approval; the manifest forbids redesign without it.
3. **Bounded reachability probe of the remaining 13 cells' targets** at the rate-domain endpoints (for example r_f = 0 and r_f → 1 at each cell's r_mat). It is diagnostic only, would separate a P01-specific problem from a systematic one before any redesign, and needs its own authorization.
4. **Record E001a calibration as failed** for this design, and carry the negative finding into the next decision.

Engineering note: a reachability check at the endpoints before B would have found this cheaply. It was not part of the preregistered sequence and was not run.
