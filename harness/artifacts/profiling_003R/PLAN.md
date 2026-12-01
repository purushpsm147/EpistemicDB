# Order 003-R profiling plan (prespecified before any timing)

**Authority:** director review 6127186223, "bounded allowed verification".

## Budget and controls
- At most **300 CPU-s** in total, including all child processes, charged to the remaining Stage A budget in `harness/BUDGET_LEDGER.json`. The reserve is never drawn automatically.
- Every invocation runs under `taskset -c <one cpu>`, `ulimit -f 65536` (64 MiB), and `python -m e001a.watchdog`.
- Combined watchdog wall limits across all invocations are at most 290 s: invocation P1 = 80 s, invocation P2 = 195 s, each with a 5 s kill grace.
- Outputs go to a dedicated directory; no temporary files remain.
- If an invocation is killed or fails, it is reported as a failure. **No adaptive re-runs, no benchmark shopping.** If the measurements are insufficient, I stop and ask the director.

## Workload (synthetic, non-study)
- Seeds: unit salt `"profile-003R"`, split `"profile"`, index 0. These are **not** manifest-seeded dev or held-out worlds.
- Cells: P05 and P12, at full manifest source sizes (2,000 suppliers, 5,000 invoices, 1,000 nodes / 4,000 edges, 200 items, 1,000 requests, 2,000 ticks).
- Provisional smoke rates: r_mat 0.05, r_f 0.2, r_nonf 0.2.

## P1: hotspot profile (baseline code only)
`cProfile`, recording the top 25 functions by cumulative time, for:
- world generation (P12);
- `run_policies`, all 29 configs (P12);
- `oracle_a.evaluate` and `oracle_b.evaluate`, in process, on that run's full query set.

These numbers are diagnostic only and are not used for the projection.

## P2: measurement (baseline tree vs optimized tree, same inputs, one pass each)
For each tree and each cell, measured with `resource` CPU (self + children):
1. world-generation CPU;
2. policy CPU for all 29 configs, and the number of policy evaluations;
3. oracle **fixed** cost: spawning A and B on one query (process start-up, unpickling, replay set-up);
4. oracle **full** cost on the full per-attempt query set: CPU per evaluator, number of value evaluations, number of auth checks, auth CPU;
5. gzip of the records (CPU and bytes).

Once per tree, the tuning-freeze analysis on synthetic aggregates: 29 configs × 20 worlds, 10,000 resamples.

**Equivalence**, which must be exact:
- identical world fingerprints;
- identical records digests (all 29 configs);
- identical oracle answer maps;
- identical freeze SHA-256.

The unit-test suite is also run against the optimized tree, outside this budget, as ordinary CI.

## Projection
- Uses fixed and marginal costs from P2 (optimized tree, worse of the two cells) and worst-case query counts (4 auth checks per request, ×2 evaluators).
- Includes generator, analysis (freeze) and I/O overheads.
- Applies a ×1.5 uncertainty factor.
- The original pilot projection is shown as the baseline.
- If B, C or D+E still exceeds its cap: **stop**, propose explicit stop or narrow options, and execute nothing.
