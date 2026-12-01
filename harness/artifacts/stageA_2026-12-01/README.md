# Stage A diagnostic pilot — single execution (Order 003-A)

**Authorization:** director review 6124415023 on PR #8. Stage A only, executed once; no rerun, reroll or tuning. This is a diagnostic. It is **not** G03 acceptance and makes no economic claim.

## Provenance

| Item | Value |
|---|---|
| Reviewed code head | `61d67c4eae524f8b1e10f6766e2d4e545bd8a104` |
| Gate head (executed) | `c3ceb0da2c0840424251c09c734eb3c4c6ceb26a`. Diff vs the reviewed head: `harness/STAGE_GATES.json` and `harness/tests/test_analysis_gates.py` only |
| Gate-head CI | `e001a-harness` success on [push 46565940911](https://github.com/purushpsm147/EpistemicDB/actions/runs/46565940911) and [PR 46565946815](https://github.com/purushpsm147/EpistemicDB/actions/runs/46565946815) |
| Manifest SHA-256 | `3cb015cbf088f32402f9113debf55b168c7e9739a8890d51cf6a642f87d65549` (git blob `dfa182ec1ec58ae0406a255c3b5a76c1110e33a5`) |
| Run window | 2026-12-01T03:06:26Z to 03:06:35Z (UTC) |

## External controls

- **One CPU.** The whole process tree was pinned with `taskset -c 2` (one logical CPU of 4). The watchdog report shows affinity `[2]` was inherited, and the harness never calls `sched_setaffinity`.
- **Wall-clock watchdog** (`controls/watchdog.py`). It starts the command in a new session and process group. At 1500 s wall it sends SIGTERM to the group, then SIGKILL after 5 s, then kills any group survivors. Before the run I tested that it kills grandchildren.
- **Per-file size limit.** `ulimit -f 65536` (64 MiB), inherited by children: the watchdog reports `RLIMIT_FSIZE = 67108864`.
- **Output paths.** A fresh dedicated run directory, and a dedicated empty `TMPDIR` that held 0 entries after the run.
- **Harness guards.** The in-harness guards (`budget.StageRun`) were also active.
- No network, no LLM, no paid or cloud service.

## Command (from `harness/`)

```
TMPDIR=<fresh tmp> taskset -c 2 bash -c "ulimit -f 65536; exec python3 controls/watchdog.py 1500 5 watchdog_report.json -- python3 -s -m e001a.cli smoke --out <fresh run dir>"
```

## Resources used

- **Time:** 4.38 s wall. The watchdog did not fire. Exit code 1, meaning Stage A did not pass.
- **CPU:** 4.28 s including all descendants (user 3.99, sys 0.29). The harness ledger recorded 4.16 s for the stage. The cap is 1800 s.
- **Disk:** 5 files in the run directory, 113,563 bytes in total (SHA-256 in `run/SHA256SUMS`).

## Result: Stage A **not passed** (9 of 10 checks)

| Check | Result |
|---|---|
| 1 oracles agree | true |
| 2 negative controls | **false**: NC1 had **0** outcome-2 events in P01; NC2 had 27 unauthorized serves (U) in P12 |
| 3 ledger sums | true |
| 4 outcome partition | true |
| 5 byte-identical re-run | true |
| 6 B0f allowed sources | true (100 B0f requests, 0 violations) |
| 7 oracle isolation | true |
| 8 no double charge | true (0 double-charged; replay-result reuse exercised on 25 requests) |
| 9 retry→abstain, scripted P12 fixture | true for all 14 fenced policies |
| 10 CE-1..CE-20 | true (20 tests OK) |

## Diagnostics (reported only)

- **Natural second-change abstention in seeded P12:** 0 events. 28 requests needed two attempts.
- **Races:** P01 had 0 race events (no request had a non-empty window). P12 had 1 race event (tick 978, item 8), which overlapped 0 actual attempt windows.
- **Compression:**
  - 2,446,396 raw bytes compress to 110,370 gzip bytes (**22.2×**), above the assumed 3×.
  - Projected worst case is 0.73 GB, within the 5 GB cap.
- **Pilot unit costs:** these come from 2 tiny worlds, and the oracle unit includes interpreter start-up amortized over only 646 value evaluations.
  - Policy: 1.61e-4 s per evaluation (2,900 evaluations).
  - Oracle: 6.14e-4 s per value (646 values).
  - Authorization: 8.5e-7 s per check (11,656 checks).
- **Per-stage pessimistic projection:**
  - B: 24,909 s vs 10,800 s cap. **Stop before stage.**
  - C: 81,119 s vs 14,400 s cap. **Stop.**
  - D+E: 125,875 s vs 21,600 s cap. **Stop.**
  - F: 347,654 s vs 36,000 s cap. **Drop F.**

## Status

Gate A was closed again after this single run. B, C, D and F stayed closed throughout.
