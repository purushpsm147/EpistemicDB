# E001a minimal deterministic harness (ENG-01, G03)

> **E001a STOPPED before confirmatory stages** (Director Order 003-R11, review 6175837044). See `docs/research/E001A_CLOSEOUT.md`. All execution gates are closed; the artifacts under `harness/artifacts/` are immutable evidence.

Implements the accepted preregistration [`docs/research/E001A_PROTOCOL.md`](../docs/research/E001A_PROTOCOL.md)
(v4 + binding director addendum, review 6106490580) and its manifest
[`docs/research/e001a_manifest.yaml`](../docs/research/e001a_manifest.yaml). This is an experiment harness only.
It is **not** a database, product or permanent stack choice.

## Tool choices (minimal, justified)
- **Python 3 standard library.** It is deterministic, has no dependency supply chain, and runs on a laptop or in CI. The harness does not use `random`; it has its own SplitMix64 PRNG (`e001a/rng.py`), so artifacts are bit-identical across Python versions and platforms.
- **PyYAML (pinned)** reads the manifest. Nothing else is installed.
- **Process isolation:** the two oracle evaluators run as separate interpreter processes (`e001a/oracle_proc.py`).

## Layout
| Module | Protocol sections |
|---|---|
| `manifest.py` | Appendix B deterministic cross-reference checks (addendum 5) |
| `seeds.py` | §10.1 seed streams, canonical parent cells, owner salt verification (never generates or prints a salt) |
| `world.py`, `events.py`, `requests.py` | §3, §5, §6.1: generator, time-indexed history, event log, partition ACL cohorts, principal sampling (addendum 1), key moves with old- and new-range counters (§3.5), L2 context flips per item-interval, race injection per validation window |
| `templates.py` | §4.1: f, O, D(c), expiry (addendum 2), C1/C2 validators |
| `engine.py` | §4.2–4.3a, §5, §7, §8: cost-charging reader (source, latency and double-charge traces), atomic fence with per-attempt trace, ACL/expiry gates, cache model, 15 policies (B6 T9 cascade, B2 per-entry invalidation), §8.4 latency kept separate from CU |
| `oracle_a.py`, `oracle_b.py` | §4.4: independent imperative and declarative evaluators; authorization is evaluated per principal and per request (CE-15) |
| `runner.py` | One authorization query per request attempt (§12.1 E; value/domain memoized only), outcome partition 1–6 plus U/T/X flags (§9.1). Oracle disagreement invalidates the cell |
| `analysis.py`, `tuning.py` | §9–§11 + addendum 4: CP bounds, screens, S2 dev filter, paired bootstrap, CPCA, decision rules, tuning freeze |
| `calibrate.py` | §3.6 Stage B bisection using both evaluators, re-check of the rounded joint rates, §3.3 floors with q_auth repair/stop (gated) |
| `smoke.py` | §13.1 Stage A checks 1–10 from runtime evidence, plus pilot unit costs, projections and measured compression (gated) |
| `budget.py` | §12.2–12.3: cumulative per-stage CPU caps (children included), projection refusal, hard artifact cap, incomplete labelling, deterministic gzip |
| `gates.py`, `STAGE_GATES.json` | Execution gates. **All stages closed** |

## Commands
```
pip install -r requirements.txt
python -m e001a.cli validate                         # manifest cross-reference checks
cd tests && python -m unittest discover -s . -p 'test_*.py'
python -m e001a.cli verify-salt --salt-file PATH     # owner-side only, offline
python -m e001a.cli smoke --out runs                 # Stage A; refused while gates are closed
python -m e001a.cli calibrate --cell C --out runs    # Stage B; also needs a passed Stage A in runs/
python -m e001a.cli dev-run --cell C --index I --out runs   # Stage C
```

## Order 003-R recovery engineering (director review 6127186223)
- **Stage A remains FAILED** (original check 2: no natural NC1 event in P01). The original artifacts (`artifacts/stageA_2026-12-01/`) are unchanged.
  - The supplementary, separately labelled detector-sensitivity fixture S1 (`fixtures.py`, `smoke.detector_sensitivity`) has three parts:
    - NC1 serves stale data on a genuine value-changing write, with authorization unchanged: outcome 2 from both evaluators, while B0f returns the new value;
    - its no-change counterpart;
    - NC2 revocation, giving U, against a fenced B4L that denies.
  - S1 asserts independently known truth and authorization. It shows detector sensitivity only.
- **Cause attribution** (`attribution.py`) replaces snapshot differencing:
  - ordered per-event pre/post keys: ins, del, upd, move_in, move_out, cert, ctx, edge_ins/edge_del;
  - change-point attribution with evaluator B's c*, so co-occurrence is not treated as causation;
  - explicit ambiguous intervals.
  - P07/P09 shares are reported as [lower, upper] bounds. **Proposed** rule for director acceptance: a share target counts as met only if both bounds are within ±20%.
- **Prefix cache:** settled chronologically after the run, ordered by (tick, request index, call order). There are no negative-age hits, and the model is identical for all policies.
- **Persistent budget ledger** (`BUDGET_LEDGER.json`, committed):
  - cumulative across invocations, run directories and stages, so a fresh directory never resets it;
  - fails closed if missing, corrupt or bound to another manifest;
  - charges max(internal, external) CPU;
  - checkpointed at every unit;
  - enforces the total cap minus the 0.5 h reserve, with no borrowing, and keeps a 50 MB metadata reserve on artifacts.

  Stage A is charged 4.282085 s (external) plus 78.953424 s of Order 003-R profiling.
- **Hard preflight** (`budget.preflight`) before any gated stage requires:
  - exactly one CPU;
  - RLIMIT_FSIZE ≤ 64 MiB;
  - a settable RLIMIT_CPU;
  - running under `python -m e001a.watchdog` with a wall limit no larger than the remaining budget.
- **Performance, exact-equivalence only:**
  - per-tick world memos (never pickled to the oracle processes);
  - incremental indexes in evaluator A;
  - step-function partition counts;
  - a bit-identical fast bootstrap;
  - an optional persistent oracle pool.

  Profiling results, equivalence checks and the updated projection are in `artifacts/profiling_003R/`. **Stage B is still projected over its cap** (STOP; options are listed there). C and D+E are projected within their caps.

## Order 003-R2 (director review 6134398456)
- **Readiness record** (`readiness.py`): B/C require a director-approved record bound to the stage, the manifest and the SHA-256 of the e001a sources. It must reference the original Stage A FAIL and S1, and carry a conservative projection within the cap. It is not a gate opening, and none exists in the repository. The proposal (`artifacts/profiling_003R2/readiness_B_PROPOSAL.json`) is **not approvable**, because B is projected over its cap.
- **Attribution:**
  - change-point values come from both isolated evaluators, batched per world;
  - write-tick changes include "time" unless a due crossing or certification expiry is ruled out;
  - changes between write ticks are "time" or "unresolved" (unresolved counts as ambiguous);
  - attribution is scoped to P07/P09;
  - the inclusive band rule is applied to the whole [L, U];
  - zero material intervals means stop;
  - targets are re-checked at the final q_auth.
- **Calibration path:** exact base-world reuse, cached O derivations and batched queries, with the unoptimized reference kept for equivalence. The oracle pool was removed.
- **Resource hardening:**
  - the preflight counts watchdog wall + kill grace + finalization, and checks the disk reserve;
  - the watchdog reconciles external CPU automatically;
  - gated stages refuse unreconciled runs and any alternate ledger;
  - an exclusive ledger lock prevents parallel runs;
  - bootstrap never overwrites an existing ledger.
- **Profiling and projection:** `artifacts/profiling_003R2/RESULTS.md`. **B is still over its cap (30,636 s ×1.5 vs 10,800 s): STOP.** Alternatives are listed there.

## Order 003-R3 (director review 6143199344)
- **Budget amendment, DRAFT, owner-approved (PR #8 comment 7331769835), not enacted:** `docs/research/amendments/AMENDMENT_01_BUDGET_DRAFT.md`. It moves B from 3 h to 10 h (hard ceiling; 7 h planning target, which is not a stop rule) and F from 10 h to 0 h, with 3 h left unallocated; the 24 h total is unchanged. Director verification is still pending.
- **Exact lazy attribution** (`calibrate_cell(lazy=True)`, the default): P07/P09 cause bounds are skipped in intermediate bisection runs, whose decisions never use them, and logged as `not_evaluated` (never zero). They are fully computed for the final joint check and every floor-repair check. `lazy=False` is the eager reference. Rates, statuses, logs and all decision-relevant counts and bounds are identical (`tests/test_r3.py::LazyAttribution`: real synthetic calibrations, including one reaching the joint, share and floor checks, plus fake paths for q_auth repair, the ambiguity stop and failure).
  - Tooling: `e001a/amendment.py` (exact text transform, budget-only diff validator, approval-gated locked ledger migration).
  - Tests: `tests/test_r3.py`, on synthetic copies only. The active manifest and ledger are untouched, and the current caps remain binding.
- **Readiness validation, strict:**
  - exact repository, PR and review URL, tied to an integer review ID, which the stage gate entry must repeat (`readiness_review_id`);
  - a 40-hex reviewed head;
  - the projection must be finite, positive and not a bool;
  - any schema error refuses.
- **Ledger concurrency:**
  - the lock is taken before the authoritative read and held for the whole run;
  - `charge_external` and migration re-read under the lock;
  - unreconciled prior runs are checked under the run's own lock;
  - parallel charges lose nothing.
- **P07/P09 cause bounds** are a conservative observed-change attribution (partial identification), not full causal identification.

## Order 003-R4 (director review 6144518290)
- **AMENDMENT_01 substantively approved; enactment preparation only.** The enacting patch proposal is in `docs/research/amendments/AMENDMENT_01_ENACTING_PATCH_PROPOSAL/`: the manifest four-field diff, the §12.2 diff, the full proposed manifest and the proposed migrated ledger. It is deterministic and not applied.
- **Migration authority:** requires exactly `OWNER_APPROVAL_01` (comment 7331769835) and `DIRECTOR_VERIFICATION_01` (review 6144518290), exactly the old and new manifest SHA-256, and no unreconciled entry under the lock. Entry values are identical when serialized, and every other field is preserved.
- **Gates:** a gate opens only when `open` is exactly `true` and its `manifest_sha256` is non-empty and matches. A readiness record must be repeated in the gate (review ID, reviewed head, code hash, manifest hash, exact authority). No cryptographic identity is claimed.
- **B budget trajectory** is written and printed at every cell boundary (`B_trajectory_after_<cell>.json`). The 7 h planning target is advisory and applies only under the enacted manifest; the hard cap is enforced separately.
- **Lazy-attribution limitation:** attribution-only oracle disagreements in skipped bisection runs are not observed. Equivalence is claimed for calibration decisions only.

## Order 003-R5 (PR #8 comment 7345219643): AMENDMENT_01 ENACTED (budget only)
- **Enacted by `amendment.enact_01`** from head `ca8e95f`. The active manifest SHA-256 is now `23b81d5933ab211e6d883c18f40c903d852b4cc40bb84056edcef7f3eddf579d` (was `3cb015cb…d65549`). §12.2 of the protocol is patched. `BUDGET_LEDGER.json` was migrated under the lock with the exact references, and all four entries and charges (193.52109 CPU-s) are preserved; `manifest_history` records the transition.
  - The ledger is migrated before any active file is replaced, so a refusal changes nothing.
  - The enacted manifest and ledger are byte-identical to the reviewed proposal files.
- **The proposal stays as historical evidence.** Its test now rebuilds it from the exact pre-amendment state, reconstructed from the enacted files by the inverse line edits (manifest SHA-256 `3cb015cb…`, pre-migration ledger SHA-256 `4b898da5…`). It is not regenerated from the amended manifest.
- **Every gate is closed.** There is no active `READINESS.json`. The **inactive** B readiness proposal is `harness/readiness_proposals/READINESS_B_PROPOSAL.json`, bound to the amended manifest and the current `code_sha256`: 24,591 s conservative projection against the 36,000 s cap, with references to S1 and the original Stage A FAIL. `readiness.require` refuses it.
- **Trajectory correction:** it now distinguishes attempts from unique successful cells. Only `outcome == "ok"` counts as a completed cell, once per cell; failed, aborted, outcome-less and duplicate attempts do not. The trajectory uses all charged CPU of the stage. An unreconciled charge is labelled *provisional* (internal estimate), and the final external charge must be reconciled before the next cell (enforced under the lock). `StageRun.set_outcome(cell, outcome)` records the cell and its outcome; an exception or halt records `aborted`.
- **StageRun lock lifetime:** `close()` inside a `with` block no longer releases the lock. The lock is held until `__exit__`'s final checkpoint. A ledger write after release refuses. The CLI no longer calls `close()` inside `with`.
- **F_sweep** has a 0 h cap and is reported as `F_dropped_by_amendment_01` by `project()`.

## Budget and artifacts (§12)
- (Superseded in part by Order 003-R: the ledger is now the single persistent `BUDGET_LEDGER.json`, not a per-run-directory file.) Each stage runs under `with budget.StageRun(...)`. Children (oracle processes, the CE suite) get an OS CPU limit (`RLIMIT_CPU`) equal to the stage's remaining budget, and this process gets a SIGXCPU guard that is re-armed at every check. Checks run between policy configurations, worlds and calibration runs. Any exception persists the consumption and labels the stage incomplete. The artifact cap counts every byte in the run directory, metadata included. Cumulative CPU (own plus waited-for children, i.e. the oracle processes) is kept per stage in `<out>/budget_ledger.json`, so the cap holds across invocations. A stage that reaches its cap is **halted**: its artifacts stay, `<stage>.INCOMPLETE.json` labels them, and the stage refuses to resume without a director decision. No stage borrows another stage's cap, and the 0.5 h reserve is never drawn automatically.
- Stage A measures per-evaluation policy, memoized-oracle and authorization-check CPU separately, and projects B, C, D+E and F pessimistically:
  - authorization at the actual **4 queries per request** (§12.1a assumed 2);
  - oracle value evaluations ×2 for origin-tick observed partitions;
  - calibration at 24 bisection runs + 1 joint + 7 floor runs per cell, including O re-derivation. B, C or D+E projected over cap → refused. F over cap → cut to ≥ 100 points, else dropped.
- Artifacts are gzip JSONL. This is the bounded artifact-format amendment the director accepted (review 6110085453), conditional on the Stage A measured compression and on cap enforcement. Gzip output is deterministic (mtime 0, no file name). Nondeterministic timing goes in separate `*.timing.json` files, never in summaries. A hard cap (`budget.artifacts.compressed_gb_max`) applies across all stages.

## Authorization model (review 6116095070)
- **Synthetic trusted gateway, not access isolation.** Every read goes through a trusted, simulated gateway that sees the full world state (`Reader`). Authorization is a **serve-time** decision: the requester must be able to read every partition of R(K) at t_serve (§5.3). The harness makes **no claim of real access isolation** between principals during reads.
- **R(K) = partitions(O) ∪ partitions(D(c))**. The policy side keeps the observed partitions of a receipt (`Entry.o_partitions`) until that receipt is replaced, and refreshes D(c) when the membership version changes. Both oracles recompute R(K) independently from their own state: observed partitions at the value's origin tick (`t_origin`: the receipt's snapshot for a stored serve, the attempt's snapshot for a fresh one), D(c) at the query tick, plus the partition of an unlogged L1 extra row. Policy-declared coverage is never passed to them.
- **L1 extra rows** are drawn from the item's authorized domain at generation. The sampler and the oracles include their partition; the policy receipt does not (latent gap).
- **Snapshot visibility.** An attempt sees only the entries stored at or before its snapshot tick (`Engine.visible`). Requests are processed in arrival order, but a long derivation can store after a later request's snapshot.

## Receipt accounting (symmetric, §8.1 + addendum 3)
Every reuse policy persists and is charged per scalar for:
- (a) the served value;
- (b) its manifest `receipt_fields`: O results count one scalar per returned field, repeated rows included, plus one per operation; f-column receipts count only id and f-columns; row versions count (id, version); counters count each value; witness ids count each id; derived-from edges count 2 for T9; hazard estimate counts 2; expiry counts 1;
- (c) serve-authorization state: the declared R(K) partitions plus one membership version.

Storage is charged on the same count from write until the entry is superseded. Policies whose receipt does not list O do not keep it. NC1 persists the value only; NC2 persists B4L's receipt.

## Accepted generator interpretations (review 6116095070)
- **g_fcol_random:** equal insert, delete and update shares. An update picks uniformly among the updatable f-columns (key moves included).
- **Arrivals:** conditional-uniform arrival ticks, exactly 1,000 requests per world.
- **Race windows:** nominal and policy-independent. Templates whose reads take 0 ticks have no window, and **T3's d = 3 is nominal**, not its actual sequential duration. Each window independently gets a race with probability race_rate. In P12 a race is an ACL toggle on a partition of R(K); elsewhere it is one g_fcol_random write on the item's domain. Stage A reports the realized overlap of races with actual attempt windows (`smoke.race_overlap`).
- **Reuse-opportunity floor:** previous-request equality, counted only for oracle-answerable requests. It is a proxy: it ignores policy-specific receipt timing and assumes every previous request refreshed the receipt.
- **P07/P09 special shares** are targets over oracle-labelled material intervals. Stage B reports the observed fractions and stops before freeze if they fall outside ±20%. Nothing is tuned.
- **Smoke check 9:** proven on a deterministic scripted P12 fixture (`e001a/fixtures.py`, labelled separately). The natural seeded P12 world is reported as-is and never rerolled. If no NC1/NC2 event is observed, check 2 fails.

## Gating (Order 003)
- Stage A (smoke on manifest-seeded development worlds), Stage B (calibration) and Stage C (development tuning) need a director-authorized change to `STAGE_GATES.json`. That change follows the director's verification of the synchronized protocol head.
- Stage B and C additionally refuse to start without a passed Stage A pilot whose projection for that stage is within its cap.
- Held-out (D) and sweep (F) need G03 acceptance **and** a separate G04 order. Held-out execution is not implemented in this PR. When it is, it will require the owner's salt, verified locally against the manifest commitment.
