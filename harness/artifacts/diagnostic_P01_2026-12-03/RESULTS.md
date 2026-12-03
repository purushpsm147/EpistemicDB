# P01 exploratory reachability diagnostic: Director Order 003-R10 (review 6171915693)

**Status: COMPLETE.** The one authorized run, executed once. This is **exploratory descriptive evidence**, not calibration and not proof of feasibility or impossibility. No rate was written, there were no retries and no other execution. The original Stage A FAIL and the Stage B STOP are unchanged.

## Authority, activation, controls
| | |
|---|---|
| Reviewed head | `7b606a041724eeb51fde881bba07e114afba3aad` (manifest `23b81d59…579d`, code `dd3c8853…e414`, plan `3bebee7c…ee11`) |
| Static size bound | Documented before activation (PR #8 comment 7381846012; `activation/static_size_bound.txt`): worst case 193,900 B ≤ 1,000,000 B |
| Activation commit | `23deecdeafaf3705d1c54c945e46b5b2bdc3982d`. Only `harness/STAGE_GATES.json` changed; only `B_diagnostic_P01` opened; the five ordinary gates explicitly false (`activation/STAGE_GATES.at_activation.json`). CI on it: 215/217, the 2 expected closed-state snapshot failures (comment 7381895366) |
| Invocation | `TMPDIR=<fresh> taskset -c 2 bash -c "ulimit -f 65536; exec python3 -m e001a.watchdog 540 5 runs/d1/controls/watchdog.json -- python3 -s -m e001a.cli diagnose-p01 --out runs/d1"`, from 14:41:16Z to 14:47:15Z |
| Watchdog | Return code **0**, `watchdog_action` **null**, wall 358.8 s, affinity `[2]`, `RLIMIT_FSIZE` 64 MiB, no group members killed after exit. The temporary directory held 0 entries afterwards. stderr was empty; stdout was 704 B |
| Ledger | Entry `B_calibration-1796308877136476080-291`: cell `P01-diagnostic`, authority URL of review 6171915693, outcome `diagnostic_complete`, internal 354.728 / external 354.754 → **charged 354.754 CPU-s**, bytes 64,708 (16,384 control reserve + 48,324 written) |
| Totals after the run | B used 616.497 of 36,000 s; total 810.018 CPU-s; artifacts 256,271 B. Reserve and unallocated hours untouched; nothing halted |
| Retained-file inventory | Run directory: progress 21,595 + result 26,681 + timing 48 + `watchdog.json` 559 + runid 201 = 49,084 B; no `.tmp` remnants. Archive with logs and activation records: 51,841 B. Both below the recorded 64,708 B, so **no upward byte reconciliation was needed** |
| Gate | `B_diagnostic_P01` removed (closed) after the run. All gates closed; no readiness record |

## Results (5 dev worlds per point; 4,183 intervals per point; every point complete; no zero-denominator world)
Estimates are the ratio of totals and the world mean with its 95% t-interval (n = 5). Bands: `p_material` [0.04, 0.06], `p_immaterial` [0.40, 0.60].

| point | r_mat | r_f | r_nonf | events/world | p_material ratio (CI) | p_immaterial ratio (CI) | in both bands? |
|---|---|---|---|---|---|---|---|
| D1 | 0.1875 | 16 | 16 | ≈ 75,000 | 0.0263 (0.017–0.036) | **0.3172** (0.274–0.361) | no / no |
| D2 | 0 | 16 | 16 | ≈ 74,600 | 0.0206 (0.015–0.026) | 0.2608 (0.215–0.307) | no / no |
| D3 | 0.1875 | 16 | 0 | ≈ 43,100 | 0.0253 (0.015–0.035) | 0.2866 (0.231–0.343) | no / no |
| D4 | 0.1875 | 4 | 4 | ≈ 19,000 | 0.0414 (0.034–0.049) | 0.2603 (0.227–0.294) | **yes** / no |
| D5 | 0.1875 | 28 | 28 | ≈ 130,500 | 0.0220 (0.015–0.030) | **0.3235** (0.259–0.389) | no / no |

**Diagnostic thresholds** (complete points; diagnostic only):
- **E1** `p_immaterial`(D1) ≥ 0.40: **not supported**.
- **E2** `p_material`(D2) ≤ 0.06: **supported**.
- **E3** `p_immaterial`(D2) ≥ 0.40: **not supported**.

Floors at every point: answerable ≈ 0.79, reuse opportunity ≈ 0.64 (both above 0.50 / 0.25).

**Strata** (pooled over worlds; immaterial share by stratum):

| stratum | intervals | D4 (r_f 4) | D1 (r_f 16) | D5 (r_f 28) |
|---|---|---|---|---|
| T1 point template | 2,087 | 0.122 | 0.095 | 0.061 |
| T2 existential template | 2,096 | 0.398 | 0.539 | 0.585 |
| popularity rank 1–10 | 2,385 (57%) | 0.114 | 0.187 | 0.226 |
| rank 11–50 | 1,296 | 0.408 | 0.470 | 0.427 |
| rank 51+ | 502 | 0.574 | 0.544 | 0.516 |

## Descriptive reading (exploratory; not causal identification)
1. **The response is concave and flattens in the tested range.** At r_mat = 0.1875, `p_immaterial` was:
   - 0.177 at r_f = 0 and about 0.21 at r_f ≈ 1 (Stage B trace, 20 worlds);
   - 0.260 at r_f = 4, 0.317 at r_f = 16 and 0.324 at r_f = 28 (5 worlds).

   The D1 → D5 change (+0.006) is well inside the interval widths. No tested point reached the band's lower edge: the highest upper interval bound is 0.389 at D5. The Order 005 fitted model, which predicted 0.40 near r_f ≈ 14, is **not supported**: it overpredicted at r_f ≥ 16. The Order 005 statement that the trace showed *no* saturation was correct for r_f ≤ 1, but the response does flatten at higher rates.
2. **The two templates behave differently.**
   - T2 intervals exceed 0.5 immaterial at r_f ≥ 16.
   - T1 point-lookup intervals stay at 0.05–0.12 and **decline** as r_f rises.
   - The most popular items (57% of intervals; short intervals) stay at 0.11–0.23.
   - A candidate mechanism, **not established**: at high fcol rates the T1 witness row is eventually deleted, an absorbing state in which O stays fixed. That would also explain why `p_material` **falls** as r_f rises (0.041 at r_f 4 → 0.022 at r_f 28).
3. **Spillover:** f-events did not push `p_material` up. At r_f ≥ 16 it fell **below** the band (0.021–0.026), even with r_mat = 0.1875. Joint calibration would need a higher r_mat at high r_f, a corner that was **not tested**. In the Stage B trace, r_mat = 0.5 at r_f = 0 gave `p_immaterial` 0.27.
4. **Limits:**
   - 5 worlds and a finite grid;
   - one r_mat contrast, which is not a minimum;
   - r_f > 30 would use the approximate sampler, so it is excluded;
   - joint high-r_mat/high-r_f points are untested;
   - nothing is known about the other 13 cells.

   This is evidence about the tested path only. It establishes neither impossibility nor amendment eligibility.

## Resources
- 354.754 CPU-s, above the unverified static estimate of about 200–350 s and within the 600 s cap.
- D5 used about 131k events per world, 93% of the 140,000 abort-only bound.
- The watchdog did not fire.
- Mean cost was about 14 CPU-s per world at about 75k events, against about 0.8 s per world at about 4.4k events in Stage B: superlinear, as flagged.
