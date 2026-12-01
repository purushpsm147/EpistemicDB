# Order 003-R2 calibration-path profiling plan (prespecified before any timing)

**Authority:** director review 6134398456, item 2. **Code under test:** head `31cf3af`.

## Budget and controls
- At most **300 CPU-s**, including children, charged to the remaining Stage A budget. This is not an additional stage or total cap, and the previous Stage A charge is retained.
- **One** invocation: `taskset -c <one cpu>`, `ulimit -f 65536`, `python -m e001a.watchdog 280 5` (wall 280 s + 5 s grace = 285 s, within the 290 s limit).
- A dedicated output directory and an empty dedicated `TMPDIR`.
- **No adaptive re-runs.** A killed or failed invocation is reported as such, with no retry.

## Workload (synthetic, non-study)
- Unit salt `"profile-003R2"`, split `"profile"`, full manifest source sizes.
- Cells: **P07** and **P09** (in attribution scope), and **P12** (all templates; out of attribution scope).
- Two rate settings: **low** (0.05 / 0.2 / 0.2) and **high** (1.0 / 1.0 / 1.0, the top of the bisection range).
- World indices 0 and 1.

## Measurements
For each (cell, rate, index), in this order. CPU is measured with `resource` (self and children separately).
1. **Base generation:** first `generate` call with an empty `base_cache` (full generation).
2. **Cached generation:** second call with the same `base_cache` and the same rates (the rate-dependent part only). The world state digest must equal step 1.
3. **`measure_full`**, optimized path, with these components:
   - labels oracle (children CPU);
   - O derivations (count and CPU);
   - effect replay;
   - attribution batch oracle (children CPU, query count);
   - total.
4. **Counts:** requests, intervals, material intervals, distinct effect ticks, attribution queries (deduplicated), the exact planned bound Σ(2 + 2·Eᵢ), and the a-priori workload bound 2·R + 2·Σ_items |effect ticks of the item's domain within its request span|.

**Ledger/IO overhead:** 200 `StageRun._checkpoint()` calls on a temporary ledger (CPU per checkpoint).

## Equivalence (exact; last step, only if at least 60 s of wall remain, otherwise reported as "not run: budget")
`measure_full(reference=True)` against the optimized path on:
- P07 low, index 0 (full size);
- P09 low, index 0 (full size);
- P09 high, index 0, at unit-test TINY sizes.

All count and bound keys must be equal.

## Projection
Inputs are the worst measured values:
- the high-rate setting for every one of the 32 runs per cell;
- base generation once per (cell, world);
- the cached generation path for each run;
- the attribution cost for P07/P09 computed from the **a-priori workload bound** × the measured per-query marginal cost (not the measured count);
- checkpoint overhead per world.

The 12 out-of-scope cells use the measured non-attribution costs of the worst measured cell. I report nominal figures and ×1.5 figures; ×1.5 is **not** a guarantee. If B's ×1.5 projection exceeds 10,800 s: **stop** and return explicit alternatives.
