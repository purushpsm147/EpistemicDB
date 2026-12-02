# E001A-AMENDMENT-01: budget-only redistribution (DRAFT, NOT ENACTED)

**Status:** draft proposal, prepared under Director Order 003-R3 ([review 6143199344](https://github.com/purushpsm147/EpistemicDB/pull/8#pullrequestreview-6143199344)). **Nothing here is active.**
- The active manifest `docs/research/e001a_manifest.yaml` (SHA-256 `3cb015cbf088f32402f9113debf55b168c7e9739a8890d51cf6a642f87d65549`) and its caps remain binding.
- Enactment requires, in order: (1) **owner approval** of the redistribution; (2) formal **director verification** of this amendment; (3) a separate, explicit stage authorization.
- This amendment authorizes no execution.

## Rationale
The Order 003-R2 prespecified projection puts Stage B (calibration) at 20,424 s nominal and **30,636 s conservative (×1.5)**, against the preregistered cap of 10,800 s (`harness/artifacts/profiling_003R2/RESULTS.md`).

The director rejected:
- narrowing calibration (for example to 5 worlds);
- relaxing any scientific requirement;
- further optimization loops.

Stage F (the exploratory sweep) has been **dropped** from the authorized plan, which leaves its 10 h allocation unused. This amendment moves part of that already-allocated time to B. The total ceiling does not grow, and no scientific rule changes. Projections are estimates, not guarantees, and B's conservative estimate (30,636 s) is below the proposed B cap (36,000 s) with no further guarantee.

## Allocation (CPU-hours)

| Stage | Current (binding) | Proposed |
|---|---|---|
| A pilot smoke | 0.5 | 0.5 (unchanged) |
| **B calibration** | **3** | **10** |
| C development tuning | 4 | 4 (unchanged) |
| D+E held-out + oracle | 6 | 6 (unchanged) |
| **F sweep** | **10** | **0 (dropped)** |
| Stage caps sum | 23.5 | **20.5** |
| Reserve (one development re-run; never drawn automatically) | 0.5 | 0.5 (unchanged) |
| **Unallocated (not spendable without a further decision)** | — | **3** |
| **Total ceiling** | **24** | **24 (unchanged)** |

Arithmetic: 0.5 + 10 + 4 + 6 + 0 = 20.5; and 20.5 + 0.5 + 3 = 24.

The 5 GB artifact cap, $0 spend, zero network calls and zero LLM calls are all unchanged.

## Exact affected manifest fields (and nothing else)

| Field | Old | New |
|---|---|---|
| `budget.stages.B_calibration.cpu_hours_max` | 3 | 10 |
| `budget.stages.F_sweep.cpu_hours_max` | 10 | 0 |
| `budget.stage_caps_sum` | 23.5 | 20.5 |
| `budget.unallocated_hours` | (absent) | 3 |

- **Proposed manifest text:** `harness/e001a/amendment.py:apply_text` applied to the active manifest. It makes exact line replacements and preserves formatting.
- **Proposed manifest SHA-256:** `23b81d5933ab211e6d883c18f40c903d852b4cc40bb84056edcef7f3eddf579d` (reproducible from the active manifest and `AMENDMENT_01`).
- **Unchanged and verified by `budget_only_diff`:**
  - every other manifest field, including the owner salt commitment (`seeds.heldout.salt_sha256`);
  - confirmatory workloads, cells, policies and configurations (baseline fairness);
  - thresholds and decision rules;
  - calibration settings (20 development worlds, max 12 iterations per bisection, ±20% tolerance);
  - the 32-run calibration bound;
  - the cost constants;
  - `cpu_hours_total_max`, `reserve_hours`, spend, network, LLM and artifact caps.
- **Manifest check addition:** when `unallocated_hours` is present, stage caps + reserve + unallocated must equal the total. Without it, stage caps + reserve must not exceed the total. The current manifest still passes.
- **Corresponding protocol text** (proposed, to apply in the same enacting change): the §12.2 caps table gains the rows above. The F row reads "0 (dropped by director decision, review 6143199344)", and a note records the 3 h unallocated time.

## Proposed ledger migration (`harness/e001a/amendment.py:migrate_ledger`; tested on synthetic copies only)

1. Refuse unless both an exact owner-approval reference and an exact director-verification reference (GitHub URLs in this repository) are supplied.
2. Refuse unless `budget_only_diff(old, new)` holds, and the arithmetic above holds.
3. Under the exclusive ledger lock, re-read the repository ledger (bound to the old SHA-256).
4. Refuse if any stage's charged CPU exceeds its amended cap, or if the total exceeds the spendable total. Current charges: A = 193.521090 CPU-s, everything else 0.
5. Carry every prior entry over **byte-identically**: original Stage A run, profiling charges, external values.
6. Append `manifest_history` with the old and new SHA-256, the amendment ID, both approval references, the total charged CPU and the entry count. Then rebind `manifest_sha256` to the new hash.
7. Never create a fresh ledger, reset, or rebind twice. After migration the old manifest no longer opens the ledger.

**Tests:** `harness/tests/test_r3.py`. These verify that:
- the proposed manifest is valid and the change is budget-only;
- any non-budget change, total change or arithmetic change is refused;
- migration of a synthetic ledger copy preserves charges, records old and new hashes, and refuses a second rebind;
- charges above an amended cap are refused;
- migration is serialized with running executions;
- the active manifest and the repository ledger are byte-identical before and after the tests.

## Preserved without change
- The original Stage A **FAIL** and its artifacts.
- The supplementary S1 fixture result.
- The salt commitment and the frozen confirmatory design.
- All prior ledger charges.

**Owner decision requested (only):** whether to approve redistributing already-allocated CPU time as tabulated above.
