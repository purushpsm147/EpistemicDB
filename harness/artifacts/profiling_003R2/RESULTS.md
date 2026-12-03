# Order 003-R2 calibration-path profiling: results, bounds and projection

**Plan:** `PLAN.md`, committed at `f8a3223` before any timing. **Code under test:** `31cf3af`, identical in harness code to `f8a3223`. **Script:** `q1_calib.py`.

**Workloads:** synthetic, non-study worlds only (unit salt `profile-003R2`, full manifest sizes). Cells P07, P09 and P12; rates low (0.05 / 0.2 / 0.2) and high (1.0 / 1.0 / 1.0); world indices 0 and 1.

## Budget used (charged to the remaining Stage A budget)

| Invocation | Watchdog | Wall used | CPU incl. children (external) |
|---|---|---|---|
| Q1 | 280 s + 5 s grace (≤ 290) | 111.9 s | **110.285581 s** (≤ 300) |

- Controls: `taskset -c 2` (affinity `[2]` verified), `ulimit -f 65536` (64 MiB).
- The watchdog did not fire, and the dedicated `TMPDIR` held 0 entries afterwards.
- Ledger Stage A total: 4.282085 (pilot) + 78.953424 (003-R profiling) + 110.285581 (003-R2) = **193.521090 CPU-s**.

## Exact equivalence (all true)

- **Cached generation:** the base world is generated once per (cell, world) and only the rate-dependent part is recomputed. The **full world state digest** equals full generation in all 12 runs.
- **`measure_full` optimized vs unoptimized corrected reference** (`reference=True`: per-interval oracle query sets, no O cache). Every count and bound key is identical on:
  - P07 low (full size);
  - P09 low (full size);
  - P09 high (TINY size).
- The optimized decomposition counts agree with `measure_full` (material intervals, attribution queries) in all 12 runs.
- Unit tests additionally cover scripted same-tick P07, generated high-rate P09, out-of-scope cells, and base-cache non-contamination across rates and q_auth.

## Measured components (CPU-s per world; the oracle figures are children CPU)

| Cell / rate | full gen | cached gen | labels oracle | O derivations (n / CPU) | material | attribution queries | planned bound | **a-priori bound** | attribution oracle | measure_full self + children |
|---|---|---|---|---|---|---|---|---|---|---|
| P07 low | 0.18–0.19 | 0.09 | 0.19–0.21 | ~900 / 0.06–0.08 | 52–55 | 290–322 | 292–326 | 2,464–2,554 | 0.17–0.18 | 0.49–0.52 |
| P07 high | 0.32–0.38 | 0.30–0.35 | 0.21–0.23 | ~885 / 0.06–0.07 | 70–76 | 1,079–1,421 | 1,112–1,454 | 6,784–7,014 | 0.24–0.31 | 0.77–0.79 |
| P09 low | 0.23–0.27 | 0.16–0.23 | 0.36–0.44 | ~840 / 0.14–0.15 | 125–129 | 2,251–2,357 | 2,316–2,396 | 5,166–5,386 | 0.62–0.66 | 1.15–1.27 |
| P09 high | 0.73–0.77 | 0.56–0.71 | 0.38–0.50 | ~585 / 0.08–0.16 | 367–376 | 17,860–20,793 | 19,404–22,458 | 22,396–25,028 | 5.46–5.47 | 5.93–6.62 |
| P12 low (out of scope) | 0.36–0.47 | 0.29 | 0.41–0.47 | ~873 / 0.27–0.37 | 75–90 | (not computed in calibration) | | 6,806–7,240 | | 0.60–0.63 |
| P12 high (out of scope) | 0.57–0.58 | 0.52–0.54 | 0.43–0.47 | ~675 / 0.16–0.18 | 262–321 | (not computed) | | 30,766–33,196 | | 0.66–0.72 |

- **Ledger/IO:** about 0.00017 s per checkpoint.
- **Base-world reuse:** saves roughly 0.1 s per run at low rates and little at high rates. Event generation dominates at high rates.

## Attribution workload bound (not a guarantee from two cells)

For a world with requests r₁ < r₂ < … per item, the change-point queries are bounded by

**N_attr ≤ Σ_items [ 2·(n_item − 1) + 2·|effect ticks of the item's domain within (first, last request]| ]**

This is the a-priori bound above. It is exact and computable from the generated history before any oracle call, and it grows with the event rate: effect ticks, not requests, dominate it. The measured batched counts are 74–92% of the bound for P09 at high rates and 12–20% for P07. The projection uses the **bound**, not the measured counts.

## Projection for B (`projection_r2.json`; prespecified rule)

Inputs:
- the high-rate measurements for all 32 runs per cell;
- base generation once per (cell, world);
- attribution for P07/P09 at a-priori bound × measured per-query cost;
- the 12 out-of-scope cells at the worst measured non-attribution run cost (1.717 s).

| | Nominal | ×1.5 | Cap | Decision |
|---|---|---|---|---|
| **B** | **20,424 s** | **30,636 s** | 10,800 s | **OVER CAP: STOP** |
| (low-rate sensitivity, not the decision basis) | 9,747 s | 14,620 s | 10,800 s | over cap at ×1.5 |

The ×1.5 factor is not a mathematical guarantee. Any configuration of the preregistered calibration needs 14 cells × 20 worlds × 32 runs = 8,960 world-runs. To fit the cap at ×1.5, the **mean run must cost ≤ 0.80 s**. The measured non-attribution run costs alone are 0.6–1.7 s.

The previous 003-R projection (B ×1.5 = 16,465 s) underestimated B. It assumed at most 1,000 attribution evaluations per world, and generation at about 0.55 s.

## Explicit alternatives (none executed; director decision required)

1. **Stop B as preregistered.** With this harness, preregistered calibration does not fit its cap. C and D+E depend on calibrated rates, so they cannot proceed either. E001a would stop or be redesigned.
2. **Exact, decision-preserving lazy attribution.** Compute the P07/P09 cause bounds only in the runs whose shares are actually evaluated: the final joint check and the floor-repair re-checks (≤ 8 of 32). The bisection decisions and every evaluated share are unchanged, but the bisection log would no longer carry share bounds. Projected B: 16,394 s nominal, **24,591 s ×1.5. Still over cap on its own.** Not implemented, per the instruction to avoid an indefinite optimization loop.
3. **A narrower new preregistration of calibration**, for example: bisect on fewer development worlds (such as 5) with the final joint and floor checks on all 20, combined with (2). Projected ≈ 7,170 s nominal, ≈ 10,760 s ×1.5, just under the cap with no margin. This changes the preregistered calibration procedure.
4. **Reallocate the dropped F budget** (36,000 s unspent) to B through a director- and owner-approved amendment of the stage caps. The conservative B + C + D+E = 30,636 + 10,072 + 15,673 = 56,381 s fits the 24 h total minus the 0.5 h reserve. This changes preregistered caps and is listed for completeness only; caps are not raised here.

No cap is raised, and no confirmatory world, configuration, threshold, cost constant or baseline is changed. No B or C execution.
