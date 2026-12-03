# Order 003-R profiling results and updated projection

All measurements follow the prespecified `PLAN.md` (committed at `5158e6a` before any timing).

**Workloads:** synthetic, non-study worlds only (unit salt `profile-003R`, full manifest source sizes, cells P05 and P12).

**Controls:** `taskset -c 1` (one CPU), `ulimit -f 65536` (64 MiB), `python -m e001a.watchdog` (5 s grace).

**Policy:** no adaptive re-runs. Every measurement is reported below, including the null result for the oracle pool.

## Budget used (charged to the remaining Stage A budget in `harness/BUDGET_LEDGER.json`)

| Invocation | Wall limit | Wall used | CPU incl. children (external) |
|---|---|---|---|
| P1 hotspots (baseline `5158e6a`) | 80 s | 22.0 s | 21.767765 s |
| P2 baseline vs optimized (`f6a0218`) | 195 s | 57.8 s | 57.185659 s |
| **Total** | 275 s (≤ 290) | 79.8 s | **78.95 s (≤ 300)** |

Stage A total in the ledger: 4.282085 (pilot) + 78.953424 = **83.235509 CPU-s**. No temporary files remained.

## Exact equivalence (P2), all true

On both cells, the following are identical between the baseline and optimized trees:
- world fingerprints;
- records digests (29 configs × 1,000 requests);
- query counts;
- oracle answer maps (one-shot, and persistent pool versus baseline);
- gzip bytes;
- the tuning-freeze SHA-256 (29 configs × 20 worlds, 10,000 resamples).

The unit tests additionally cover:
- the fast bootstrap against the generic one, bit-identical, including the zero-denominator blocker;
- memoized world queries against direct ones;
- the pool against one-shot oracles;
- the existing CE-1..20 and every other unit fixture.

## Measured costs (CPU-s; P12 is the worse cell)

| Component (per full world) | Baseline | Optimized |
|---|---|---|
| world generation | 0.195 | 0.277 (noise; code unchanged apart from memo set-up) |
| 29 policy configs × 1,000 requests | 5.343 | **2.561** |
| oracle, one-shot, full query set (59,181 queries; 3,857 memoized values), both evaluators | 2.099 | **1.259** |
| — evaluator A, value part | 1.048 | **0.296** |
| — evaluator B, value part | 0.429 | 0.343 |
| oracle fixed cost (2 spawns + unpickle, 1 query) | 0.142 | 0.128–0.161 |
| oracle via persistent pool (1 query + full set) | — | 1.402, versus 1.39 one-shot: **no measurable saving**, because unpickling the world dominates; reported as a null result |
| gzip of records | 0.948 | 0.956 |
| tuning freeze, one cell (analysis) | 13.19 | **10.80** |

## Why the original pilot projection overran

The original projection used unit costs from the Stage A pilot: two 50-request worlds and 646 oracle values. It had three compounding problems:
- **Fixed cost amortized as marginal.** Interpreter start-up was spread over very few oracle values, giving 6.1e-4 s per value. At full size the measured cost is 1.66e-4 s per value (both evaluators), plus 1.9e-5 s per query.
- **Worst-case value count.** It multiplied that unit by the worst-case count of distinct values (§12.1: 64.96 M for C), ×2 for origin partitions. Measured memoization yields 3,857 distinct values per 59k queries.
- **Missing overheads.** It ignored analysis, generation and I/O.

Applying the corrected formula to the **unoptimized baseline tree** gives C ≈ 3,119 s and D+E ≈ 4,804 s, against the original 81,119 s and 125,875 s. So the method, not start-up alone, explains most of the 5.6× overrun. The optimizations reduce costs further.

## Updated projection (`projection.json`)

**Inputs** (optimized tree, worse cell):
- generation: 0.277 s per world;
- policy: 8.8e-5 s per evaluation;
- oracle: 0.161 s fixed, 1.9e-5 s marginal per query, 1.66e-4 s per value evaluation (both evaluators), 2.1e-6 s auth per query;
- gzip: 0.96 s per world;
- freeze: 10.8 s per cell.

**Worst-case query counts:** 4 authorization queries per request, ×2 evaluators.

**Two variants:**
- (i) *measured memoization:* per-query marginal on worst-case query counts;
- (ii) *worst-case distinct values:* every query is a distinct value evaluation, with no memo sharing. This is the stricter bound.

**Uncertainty:** ×1.5.

**Stage B per run** (14 cells × 20 worlds × 32 runs):
- generation ×2 (calibration event rates exceed the profiled rates);
- oracle on 1,000 queries;
- 2 O re-derivations per reuse interval;
- up to 1,000 attribution value evaluations.

| Stage | Cap | (i) nominal | (i) ×1.5 | (ii) nominal | (ii) ×1.5 | Decision on (ii) ×1.5 |
|---|---|---|---|---|---|---|
| B | 10,800 | 9,638 | 14,456 | 10,977 | **16,465** | **OVER CAP: STOP** |
| C | 14,400 | 1,861 | 2,792 | 6,715 | 10,072 | within cap |
| D+E | 21,600 | 2,917 | 4,376 | 10,449 | 15,673 | within cap |
| F | — | — | — | — | — | dropped from the plan (director) |

Original pilot projection, shown as the baseline only: B 24,909, C 81,119, D+E 125,875.

### Stage B is still projected over its cap: options (none executed)

1. **Stop B as preregistered.** Nothing proceeds to calibration.
2. **Further exact-equivalence work on the calibration path only**, then re-profile under a new director-approved budget. Candidates:
   - generate the base world once per (cell, world) and reuse it across the 32 bisection runs; the base does not depend on event rates;
   - derive O incrementally between consecutive requests;
   - batch attribution value evaluations per item.

   The expected saving is uncertain and **not claimed**.
3. **A narrower new preregistration for calibration**, such as fewer bisection iterations or a coarser tolerance. This requires a protocol amendment and director approval. I do not recommend it before option 2 has been tried.

No cap is raised. Confirmatory worlds and configs are not reduced. Baselines are not weakened.
