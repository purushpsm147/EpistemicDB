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
| `world.py`, `events.py`, `requests.py` | §3: generator, time-indexed history, event log, partition ACL cohorts, principal sampling (addendum 1) |
| `templates.py` | §4.1: f, O, D(c), expiry (addendum 2), C1/C2 validators |
| `engine.py` | §4.2–4.3a, §5, §7, §8: cost-charging reader, atomic fence, ACL/expiry gates, cache model, 15 policies |
| `oracle_a.py`, `oracle_b.py` | §4.4: independent imperative and declarative evaluators; authorization is evaluated per principal and per request (CE-15) |
| `runner.py` | Outcome partition 1–6 plus U/T/X flags (§9.1). Oracle disagreement invalidates the cell |
| `analysis.py`, `tuning.py` | §9–§11 + addendum 4: CP bounds, screens, S2 dev filter, paired bootstrap, CPCA, decision rules, tuning freeze |
| `calibrate.py` | §3.6 Stage B bisection (gated) |
| `gates.py`, `STAGE_GATES.json` | Execution gates. **All stages closed** |

## Commands
```
pip install -r requirements.txt
python -m e001a.cli validate                         # manifest cross-reference checks
cd tests && python -m unittest discover -s . -p 'test_*.py'
python -m e001a.cli verify-salt --salt-file PATH     # owner-side only, offline
python -m e001a.cli smoke | calibrate --cell C | dev-run --cell C --index I   # refused while gates are closed
```

## Gating (Order 003)
- Stage A (smoke on manifest-seeded development worlds), Stage B (calibration) and Stage C (development tuning) need a director-authorized change to `STAGE_GATES.json`. That change follows the director's verification of the synchronized protocol head.
- Held-out (D) and sweep (F) need G03 acceptance **and** a separate G04 order. Held-out execution is not implemented in this PR. When it is, it will require the owner's salt, verified locally against the manifest commitment.
