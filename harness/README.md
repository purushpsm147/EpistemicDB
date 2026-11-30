# E001a minimal deterministic harness (ENG-01, G03)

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

## Budget and artifacts (§12)
- Each stage runs under `budget.StageRun`. Cumulative CPU (own plus waited-for children, i.e. the oracle processes) is kept per stage in `<out>/budget_ledger.json`, so the cap holds across invocations. A stage that reaches its cap is **halted**: its artifacts stay, `<stage>.INCOMPLETE.json` labels them, and the stage refuses to resume without a director decision. No stage borrows another stage's cap, and the 0.5 h reserve is never drawn automatically.
- Stage A measures per-evaluation policy, memoized-oracle and authorization-check CPU separately, and projects B, C, D+E and F from the §12.1 worst-case counts. B, C or D+E projected over cap → refused. F over cap → cut to ≥ 100 points, else dropped.
- Artifacts are gzip JSONL. This is the bounded artifact-format amendment the director accepted (review 6110085453), conditional on the Stage A measured compression and on cap enforcement. Gzip output is deterministic (mtime 0, no file name). Nondeterministic timing goes in separate `*.timing.json` files, never in summaries. A hard cap (`budget.artifacts.compressed_gb_max`) applies across all stages.

## Implementation interpretations for director confirmation
- **Race per window** (§6.1, "race rate 0.01 per window"; P12 0.05). A window is a request attempt's validation window (t_val0, t_serve] for the template's fresh derivation (scan 1 tick, S_api call 2). Attempt 1's window is (t, t+d] and the retry's is (t+d+1, t+2d+1]. Each window independently receives one race with probability race_rate. Templates whose reads take 0 ticks (point, index, counter, graph) have empty windows. In P12 a race toggles one principal on one partition of R(K) (revocation race); elsewhere it is one g_fcol_random write on the item's domain.
- **g_fcol_random kind shares.** The manifest lists the kinds but no shares, so insert, delete and f-column update are drawn uniformly. An update picks uniformly among the updatable f-columns, key field included, so key moves occur.
- **Served-reuse opportunity floor** (§3.3), measured policy-independently: a non-first request on an item, by an oracle-authorized principal, where c* equals c* at the item's previous request.

## Gating (Order 003)
- Stage A (smoke on manifest-seeded development worlds), Stage B (calibration) and Stage C (development tuning) need a director-authorized change to `STAGE_GATES.json`. That change follows the director's verification of the synchronized protocol head.
- Stage B and C additionally refuse to start without a passed Stage A pilot whose projection for that stage is within its cap.
- Held-out (D) and sweep (F) need G03 acceptance **and** a separate G04 order. Held-out execution is not implemented in this PR. When it is, it will require the owner's salt, verified locally against the manifest commitment.
