# E001a closeout: STOPPED before confirmatory stages (Director Order 003-R11)

**Decision:** [review 6175837044](https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-6175837044) (Order 003-R11, 2026-12-03), option A: **E001a is stopped as designed.** The frozen calibration failed, and further outcome-driven search or narrowing is not justified.

**This is not a disproof of knowledge reuse.** H1 and H2 are **untested, not rejected**. Any future scientific redesign needs prospective approval and a new preregistration.

## Status
| Gate / stage | Status |
|---|---|
| G01, G02 | Passed (PR #4, PR #6) |
| G03 (ENG-01 harness, PR #8) | **Not passed**; stopped |
| G04 (held-out, sweep) | **Never opened** |
| Stage A pilot smoke | Run once: **FAIL** (9/10; check 2). S1 supplementary detector pass only |
| Stage B calibration | Run once under Order 003-R6: **STOP** at the first cell (P01 `failed_r_f_report_to_director`); 0/14 cells calibrated |
| P01 exploratory diagnostic | Run once under Order 003-R10: complete; no joint target achieved |
| Stages C, D/E, F | Never run (F dropped by AMENDMENT_01) |
| Execution gates | **All closed** (`harness/STAGE_GATES.json`); no active readiness record |

## Immutable evidence (frozen; not to be modified)
| Evidence | Location | Commit |
|---|---|---|
| Protocol and manifest (AMENDMENT_01 enacted; SHA-256 `23b81d59…579d`) | `docs/research/E001A_PROTOCOL.md`, `docs/research/e001a_manifest.yaml`, `docs/research/amendments/` | `8328d5d` |
| Stage A FAIL | `harness/artifacts/stageA_2026-12-01/` | `d030c9a` |
| Profiling (P1, P2, Q1) | `harness/artifacts/profiling_003R/`, `harness/artifacts/profiling_003R2/` | `6d8040b` |
| Stage B STOP (P01 trace, controls, archived readiness and activation) | `harness/artifacts/stageB_2026-12-03/` | `57837d7` (activation `be88a1d`) |
| P01 exploratory diagnostic (results, progress, controls, activation, size bound, decision memo) | `harness/artifacts/diagnostic_P01_2026-12-03/` | `d4b58df` (activation `23deecd`) |
| Canonical budget ledger | `harness/BUDGET_LEDGER.json` | `d4b58df` |
| Director decisions | PR #8 reviews 6124415023 → 6127186223 → 6134398456 → 6143199344 → 6144518290 → comment 7345219643 → 6163092640 → 6164500255 → 6164596925 → 6171595262 → 6171915693 → 6175837044 | — |

## Key findings
- **Stage B, P01** (20 dev worlds): r_mat converged (0.1875, giving `p_material` 0.0506). `p_immaterial` could not reach the band [0.40, 0.60] within the frozen r_f search interval [0, 1]: it ranged from 0.177 to 0.213.
- **Diagnostic, P01** (5 dev worlds; exploratory). At r_mat = 0.1875, `p_immaterial` was:
  - 0.260 at r_f 4;
  - 0.317 at r_f 16 (95% interval 0.274–0.361);
  - 0.324 at r_f 28 (0.259–0.389).

  `p_material` fell as r_f rose (0.041 → 0.022). No point lay in both bands. T1 point-lookup intervals and the most popular items' intervals stayed low.

## Resources (canonical ledger; total 24 h / 5 GB / $0)
| Stage | Charged CPU-s | Cap (s) | Remaining (s) |
|---|---|---|---|
| A pilot smoke (Stage A + profiling) | 193.521 | 1,800 | 1,606.479 |
| B calibration (Stage B P01 + diagnostic) | 616.497 | 36,000 | 35,383.503 |
| C dev tuning | 0 | 14,400 | 14,400 |
| D/E held-out and oracle | 0 | 21,600 | 21,600 |
| F sweep | 0 | 0 (dropped) | 0 |
| **Total** | **810.018** | 73,800 (stage caps) | 72,989.982 |

- The 1,800 s reserve and the 10,800 s unallocated are untouched and not spendable.
- Artifacts: 256,271 B of 5 GB. $0 spent.
- Remaining budget confers **no authority**: no reruns, new studies or budget changes without a new decision.

## Explicit limitations
- The diagnostic used 5 worlds and a finite grid with one r_mat contrast. Its intervals are descriptive, **not** proof of impossibility.
- The joint high-r_mat/high-r_f corner was untested, and rates above 30 use the approximate sampler.
- The other 13 cells were never calibrated, so their reachability is unknown.
- The cost extrapolation (superlinear at high rates) is conditional, **not** a proven lower bound.
- The candidate mechanism (T1 witness-row deletion as an absorbing state; short Zipf intervals) is **not established**.
- The harness, oracles and attribution were tested on synthetic, micro-world and development data only. No held-out data was ever accessed or unsealed.
- Atomic checkpoints protect against torn files, not power loss; killed-process tests were simulated.

## What remains in force
- No merge authorization yet. PR #8 awaits an archival merge-readiness assessment.
- FOUND-01 proceeds separately under Order 006. RES-02 R01 (PR #11) is under separate review.
