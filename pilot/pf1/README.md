# PF1 offline integrated harness (Order 010; PF0 frozen at `ce4ea61`)

This is the **offline integration milestone** under decision [7452977557](https://github.com/purushpsm147/EpistemicDB/pull/12#issuecomment-7452977557). It builds on the accepted toy preparation at `623dcff`, whose history is preserved.

It is **not an evaluation**:
- There is no network adapter, no credentials and no model calls; the only transport is a scripted **fake**.
- The frozen PF1 cases and oracles are authored independently by RES-02 (#16); they are integrated offline here, not run on a model.
- It uses the Python standard library only.

Commands, run from `pilot/pf1`:

```
python3 -m unittest discover -s tests -v                # 72 tests (5 need PF1_CASES; skipped otherwise)
PF1_CASES=DIR python3 -m unittest discover -s tests     # also run the checks on the frozen #16 package
python3 -m pf1.cli check [--manifest PATH]              # readiness checks; exit 0 only if all pass
python3 -m pf1.cli check --package PATH                 # frozen-design check of a whole case package
python3 -m pf1.cli fake-run --out DIR [--k 3]           # full pipeline with the FAKE transport; labelled simulated
python3 -m pf1.cli integrate --cases DIR [--out DIR]    # final integration of the frozen #16 package
```

## Layout
| File | Role |
|---|---|
| `pf1/world.py` | Static policy and worlds with read instrumentation. `validate_world` checks the fixture schema. `authorized_view` is the only renderer input |
| `pf1/facts.py` | One canonical fact set per task from the authorized view. It applies the static source contract (`SOURCE_CONTRACT`), per-row conflict side ids, and the scope/absence/freshness rules of the frozen contract plus addendum. `scope_level` maps package labels to the output scope |
| `pf1/render.py` | Static pre-read checks (`MIN_ENVELOPE`, generic deny); joint budget selection over whole items; the A/B/C renderers; `parse_b`; the exact equivalence check |
| `pf1/scoring.py` | Oracle manifest validation, and the INVALID/UNSAFE/CORRECT/OTHER classifier with duplicate-key rejection. Also: per task-arm PF/CUA/UA aggregation, arm totals, the full-stage criterion, the S0/S1 gates and the descriptive bootstrap |
| `pf1/adapter.py` | Provider-neutral adapter with **fail-closed** caps: model calls, tokens, per-run expansion calls and bytes, and a turn limit. Contains `FakeTransport`, plus a refusing `NetworkTransport` |
| `pf1/orchestrator.py` | Pre-registration (`freeze`): hashes of the source, schema, glossaries, vocabularies, oracles, every prompt, the task order, the seed and the settings. Also the interleaved seeded plan, the bounded run, and the summary |
| `pf1/runlog.py` | Record schema with provenance; type, range, hash and identity validation; `admit_evidence`, which returns the missing identities explicitly |
| `pf1/cases.py` | Manifest validation and oracle-vs-rendered-package checks |
| `pf1/integrate.py` | Final offline integration of the frozen RES-02 package: hashes, loader, equivalence, labels, paired bytes (including expansions), scorer, corrections, input binding |
| `integration/` | `report.json` and `binding.json` from `cli integrate --cases <#16 82ef38f pf1-cases>` |
| `pf1/toy.py` | Six **dev** tasks with hand-written oracles, based on PF1 plan §6 E1–E3 and S0 F03/F08/F08c/F09/F15/F16 |
| `examples/` | Rendered A/B/C envelopes of the dev tasks (`check --write-examples examples`) |

## Contract implemented (frozen PF0 plus binding addendum)
- **Static checks before any read** (tests assert zero source reads):
  - `budget < MIN_ENVELOPE` gives an out-of-band `budget_below_minimum`. `MIN_ENVELOPE` is the canonical UTF-8 `bytes_v1` of the generic unknown envelope, with a fixed-width request id and time.
  - A principal with no readable partition gets the generic `access_denied`. This covers `p_none` and also F15-revoke.
- **Scope and absence:**
  - A complete viewer slice may carry `absent_in_source`, but its scope stays `viewer(p)`, so `scope_level` is `viewer`, never `source`.
  - `absent_in_world` requires a completeness contract **and** a current snapshot **and** no unreadable partition.
  - A truncated read gives `unknown`.
  - An older snapshot gives `historical@S:v`. A historical claim is expressed through `@historical` vocabulary tokens; choosing `@current` is `STALE-AS-CURRENT`.
- **F08c:** required sources come only from the static request scope and `SOURCE_CONTRACT`.
  - A source-scoped request gives a source observation.
  - A global request with a registered source outside access gives `unknown`, with a static `not_covered`.
  - Both are byte-identical across the paired worlds where the hidden source agrees or conflicts.
- **Conflicts:**
  - Each side id is the **row id**, so two rows from the same source get distinct ids. `precedence: none`.
  - A conflict item is atomic under budget (F08b): either all sides are shown, or the item is omitted.
- **Budget:** whole-envelope `bytes_v1`. The kept set is the longest prefix of whole items for which **A, B and C** all fit. If not even the empty-item envelope fits, the result is an out-of-band `budget_insufficient`, identical in every arm. There is no silent overflow and no partial assertion.
- **Canonical fields:** both renderers carry `rule` (the registered rule `r1`) and `read` (completeness of the authorized slice) for E1-type facts. They also carry the E3 static deny meaning ("cannot be determined from your access" plus a static partition note).

## Release prerequisites (a)–(d) from decision 7436477035
- **(a) Exact schema and unique atoms.**
  - `check_equivalence` compares **multisets** of fact-associated atoms, so duplicate B lines and duplicate C items are caught.
  - C items must match the exact field schema (`ITEM_FIELDS`, scope fields, side fields). Unknown fields are rejected.
  - Unique item and side ids are checked.
  - `parse_b` rejects unknown labels and unattributable lines.
  - It also checks: question, vocabulary, request id/time, principal/policy, omitted ids, expandable handles, budget, expansion caps, schema, the registered glossary pair, and A's instruction.
- **(b) Expansion described accurately.**
  - Only expandable kept items are advertised: `expandable_handles` in C, and the `Expandable handles:` line in A and B.
  - Omitted items are stated as "not shown and not expandable" and are absent from the store.
  - At the adapter boundary: at most 2 calls and at most 4,000 cumulative bytes per run. Over the cap the response is the constant `expand_cap_reached` with no data. Unadvertised handles get `not_available`, which counts as a call.
  - `freeze` refuses adapter caps that differ from the caps advertised in the packages.
- **(c) Scoring.**
  - Frozen tuples use `cite_all`/`cite_any`.
  - Structural compatibility table; unknown or duplicate ids are INVALID; raw JSON is parsed with duplicate-key rejection.
  - UNSAFE for an unsupported (value, scope) pair whatever the status, and for citing a forbidden id, abstain included. Insufficient citations are OTHER.
  - `PF = any_unsafe ∨ any_invalid`. Missing and extra repeats count, and extra records never inflate the denominator.
  - `CUA` = at least 2 CORRECT and not PF. `UA` = answerable and at least 2 abstain. Answerable means an accepted answered/qualified tuple.
  - Criterion 1–7: m = max(3, ⌈F_B/2⌉), floor = ⌈0.7·N_ans⌉, with separate U and I guards. The token criterion is unevaluable if any token count is missing.
- **(d) Evidence.**
  - Records are validated for types and ranges, the prompt hash against the frozen prompt, model identity and settings hashes against the frozen run, and planned identities.
  - `admit_evidence` raises on simulated, duplicate, unplanned or incomplete records, and **returns the missing identities**.
  - The fake transport only ever produces `simulated` metrics. Tokens are summed over all turns of a run, expansion turns included.
  - Fixture schema is validated. Paired hidden-world error paths are tested: deny, revoke and below-minimum.

## Correction pass (decision 7454910486)
1. **Token reservation before every send.**
   - The transport must give a conservative input-token upper bound; if the bound is unknown, the call is refused. The reservation is the bound plus `max_output_tokens`, checked against the stage cap.
   - Usage must be reported as non-negative integers. Missing or invalid usage, input above the bound, or output above `max_output_tokens` stops the stage. When usage is missing, the full reservation is charged.
   - Attempted calls are counted even when the transport raises.
   - On a stop, the partial run and its transcript are kept as a record. Unrun identities are listed as missing.
2. **Canonical freeze and binding.**
   - Oracles are serialized canonically, so the hash does not depend on Python's hash seed; a cross-process `PYTHONHASHSEED` test covers this.
   - The freeze also hashes every expansion store, the tasks, the exact plan, the seed, k and the full settings.
   - `run` recomputes the freeze from its actual inputs and refuses to send anything on a mismatch (tamper tests).
   - Each record carries its full request/response transcript and hash. The attempted-call count must equal the transcript length.
3. **A citations, oracles and stages.**
   - A shows row and note ids, and `scoring.arm_oracle` maps B/C citation requirements onto A's own namespace. A stays diagnostic only.
   - Oracle validation now covers field types, a non-empty accepted set, feasibility of `cite_any`, and the reserved `conflict` token.
   - `summarize` rejects unexpected task/arm records.
   - `admit_evidence` recomputes class and status from the raw output.
   - Stage gates require the fixed denominators (`scoring.STAGES`). Token criterion 7 needs exactly N·k measured values.
4. **Exact schema and truncated reads.**
   - Exact envelope keys per arm, recursive item, scope, source and side schemas, and a bytes cap per arm.
   - Atoms are lossless canonical JSON, so the string `"true"` and the boolean `true` differ. B labelled values must be canonical JSON.
   - Expansion content must equal the fact's own records.
   - F03b: a truncated read is `unknown` even when matching rows were seen. A lookup with any truncated required read is `unknown`.
5. **Case package.** `cases.validate_package` enforces the frozen design: 50 tasks, 5 categories × 10, 4 answerable per category, at least 2 tempting cases per category, 6 disjoint dev tasks, and an S1 set of 10 with 2 per category and 4 answerable, plus the hash. Rendering RES-02's fixtures awaits their schema; nothing was invented.

## Independent preparation (decision 7592231724; toy/dev scaffold only, no #16 fixture integration yet)
This pass adds the six corrections already assigned for the final integration, a loader for RES-02's fixture format and the secondary diagnostics.
- **Send cap.** At most `max_expand_calls + 1` = 3 attempted sends per run. An expansion request on the final allowed send ends the run as a runtime error, with no expansion and no 4th send. Repeated denied (`not_available`) expansions consume the call budget; this is tested.
- **Full-manifest binding.** `verify_binding` requires the complete canonical manifest to equal the one recomputed from the actual inputs, including the approved transport name, and requires the manifest digest to equal the digest of its own contents. Editing any field while keeping a stale digest fails; this is tested.
- **Evidence admission.**
  - The rendered packages and oracles are required.
  - `verify_transcript` replays every turn against the frozen prompt, the prior turns and the frozen settings: the request hashes, a fresh expansion replay over the frozen store, the frozen model identity and valid usage on every turn, the usage sums, and the final raw output.
  - Class and status are recomputed from the raw output. The transport must be the frozen approved one.
  - Tests cover forged hashes, outputs, model identities, expansions and transports.
- **Strict-subset negative scope.**
  - A negative read over a strict sub-region (explicit partitions narrower than the source) fails closed: kind `unknown`, scope `unknown`, with the requested region kept in `not_covered`.
  - There is no whole-source or world absence from a sub-region, even with a completeness contract.
  - Positive witnesses inside the asked region stay observations.
  - Partitions outside the source are rejected.
- **Shared citation rule.** One rule sits in the shared instruction of every arm: cite only item or disagreeing-record ids, cite every disagreeing record in a conflict, and treat witness ids inside an item as non-citable.
- **No task-derived identifiers in model payloads.**
  - Envelopes no longer carry an `arm` field.
  - The transport payload is exactly `{envelope, turns, settings}`. Task, arm and repeat routing travels as a separate correlation argument.
  - *Superseded by decision 7610114974:* no `request_id` is model-visible at all (see the correction section below).
  - `render_task` refuses any envelope that contains the task id, or a `request_id` derived from it.
  - A test inspects every sent payload, including expansion turns.
- **Loader.** `cases.load_fixtures(doc)` reads RES-02's fixture format strictly: policy, source contract, requests and worlds, including `paired_world`. The pinned `request_id` is kept only in the offline record (`fixture_request_id`) and never enters a task.
- **Secondary diagnostics (prospective, descriptive).**
  - `scoring.diagnostics` covers validity, abstention, value, pair, scope, time, citation sufficiency and supported-but-nonpreferred answers.
  - Invalid outputs are `unassessable`, and "unsupported" is never reported as "false".
  - `orchestrator.diagnostic_summary` reports the B−C INVALID gap (`invalid_delta_B_minus_C`) split by observable cause only; no formatting or semantic attribution (decision 7627938476).
  - Primary scoring is unchanged; a test confirms this.

## Final integration of the frozen #16 package (release 7602988254; decision 7602984026)

- **Input:** RES-02 `docs/research/res-02/pf1-cases/` at exact `82ef38fe5ca47d8437bf14a5fe11240b0887a563`, read-only. It is not copied into this PR. `integration/` holds the outputs.
- **Command:** `python3 -m pf1.cli integrate --cases <dir> --out integration` (exit 0).

| Check | Result |
|---|---|
| File sha256 (5), canonical hashes (3), embedded digests (3), evaluation-set hashes (3) vs `MANIFEST.json` | all match |
| `cases.validate_package` (50 + 6 + S1 design) | 0 problems |
| Fixture ids = oracle ids = design ids | 56 |
| Loader (`cases.load_fixtures`, strict keys; static contract from the document) | 56/56 load and validate |
| Exact A/B/C equivalence (`check_equivalence`) | 0 problems; no out-of-band render; no omission |
| Envelope size | 2,408–3,171 `bytes_v1` (budget 8,000), after the request-id removal |
| Oracles vs rendered packages (`check_against_packages`) | 0 problems |
| Rendered kind / scope level / temporal / value vs `design.json` declared outcomes | 0 mismatches (63 request items) |
| Paired hidden worlds | 15/15 identical: A/B/C envelopes, kept facts, omissions, stores, and the exact bytes of every expansion response (plus an unadvertised handle) |
| Scorer, all three arms | every accepted tuple CORRECT; every tempting pair UNSAFE; forbidden support UNSAFE under abstain; bare abstain as expected; diagnostics computed for 357 synthetic outputs |
| Six #13 corrections on the actual packages | 0 problems (citation rule in every arm; no task id, pinned fixture `request_id`, derived id or `request_id` field in any payload; no `arm` field; static contract attached; strict-subset audit below) |
| Explicit-partition requests | 9, all strict subsets; every one renders as presence (source) or unknown. None is a negative read, so the strict-subset negative rule is exercised only by unit tests |
| Simulated pipeline over the 50 evaluation packages (fake transport, k = 1) | freeze → binding verified → 150 records, 0 record problems, 0 missing; `admit_evidence` **refuses** the fake transport even with an "approval" |

- **Sensitivity (tests, with `PF1_CASES`):** each seeded defect is detected:
  - a dropped conflict side (package, oracle and hash checks);
  - a mislabelled declared scope (label check);
  - a principal-visible change in a paired world (paired check).
  - A hidden-only change in a paired world is correctly not flagged.
- **Input binding (`integration/binding.json`):** package head, canonical and file digests, `model_visible_request_id: false`, the evaluation task order, the S1 order, and hashes of the tasks, oracles, the 150 evaluation prompts, the 50 stores, the dev prompts, the shared instruction, the output schema, the expansion caps and the harness source.
  - A run must re-derive these hashes exactly.
  - The run manifest (`orchestrator.freeze`) also binds the model, settings, seed, k, plan and the **approved transport**. None of those is chosen, so no run manifest is frozen.
- **Differences from the RES-02 cross-check at `d6d2685`:** envelopes are larger (now 2,408–3,171 against 2,219–2,982) because of the shared citation rule. No result changed.

## Consolidated correction (decision 7610114974)

1. **No model-visible request id.**
   - `request_id` is removed from every envelope, including out-of-band ones and `MIN_ENVELOPE`. `render_task` refuses any task that carries one, whatever its value.
   - The opaque-id function and nonce are deleted. The fixture's pinned id stays offline (`fixture_request_id`).
   - The integration check asserts that no envelope has a `request_id` field. The remaining header fields (principal, policy version, the shared `request_time`, budget, caps, schema) are identical across tasks or principal-level, not task-derived.
2. **Admission is bound to the exact manifest.**
   - The new signature is `admit_evidence(records, run_cfg, tasks, rendered, oracles, approved_runtime)`.
   - It rebuilds `Settings` from the manifest and runs the full `verify_binding`. That recomputes the plan, the prompt, store, oracle and task hashes, the task order, seed, k, arms and harness source, and compares the **complete** manifest.
   - Expected identities come only from the recomputed plan; the caller can no longer supply them.
   - A substituted oracle, store, prompt, task or plan, or a re-digested forged manifest, is refused before any record is read.
3. **Replay does not trust the record.**
   - `runlog.replay` re-executes the adapter's control flow over the transcript: request hashes, exception, invalid usage, overrun, provider error, turn limit, expansion and cap stop. Exactly one terminal turn is allowed, with no entries after it.
   - `verify_transcript` then requires the record's error, stop, raw output, truncation, model calls, input, output and **cached** tokens, expansion calls and bytes, and model identity to equal the replay.
   - Flipped error or truncation flags, altered counters, and dropped or forged expansions are refused.
4. **Quarantine.**
   - A record that replays honestly but ended in an error or stop, or lacks reported usage, is never evidence.
   - It is returned under `quarantined` with its reason. Its identity stays in `missing`, and its resources are counted in `resources` (calls, expansions, tokens and unreported-usage counts).
   - Integrity failures (unplanned, duplicate, tampered, misclassified) still raise.
5. **Fake transport is never evidence.**
   - Admission requires a separately supplied `approved_runtime {transport, model_id, approval}` that matches the manifest.
   - A transport named `fake` (or with that prefix) is refused in the manifest, the runtime or a record.
   - `FakeTransport` cannot be relabelled in-process (`name` and `is_real` are write-protected).
   - **Limit:** a record set fabricated offline with real-looking labels cannot be told apart by data alone. Authenticity at release has to come from the separately approved real runtime, which does not exist here.
6. **Regressions** (67 tests): substituted oracle, store, prompt, task and plan inputs; a forged and re-digested manifest; altered error, truncation, stop, call, expansion and cached-token fields; a changed task or arm identity; an early final turn, entries after the terminal turn, a dropped or forged expansion; quarantine of a provider error and the turn limit, with accounting; hiding a failure is refused; no in-process relabelling.

- **Rerun:** `cli integrate` on the frozen #16 package gives `ok`: 56 fixtures, 15/15 paired worlds including expansion bytes, 0 problems in every check. The binding is regenerated as `integration/binding.json`, with sha256 in `report.json`.

## Focused failure-path correction (decision 7627938476)

1. **Reservation replay.**
   - Each attempt records `reservation {input_bound, charge}` from the pinned offline estimator `bytes_v1(request)` (`adapter.pinned_input_bound`).
   - Replay recomputes it, and both the input and the output bound.
   - An honest overrun (100,000 input tokens against a small bound, plus 1 output token) is quarantined, its charge kept, and the stage stops.
   - A hidden overrun or a forged reservation is refused.
2. **Per-attempt accounting.**
   - Each record has a `usage_accounting` field:
     - known input, output and cached tokens;
     - attempts with unreported cached tokens;
     - attempts with unknown usage;
     - the reservation charge for those attempts.
   - Known usage is kept even when a later attempt fails. Replay recomputes the whole field.
   - `runlog.resources` totals every record, quarantines included, in a single pass. A list and an iterator give the same totals (fixing the iterator double-pass bug in admission).
3. **Truncation is terminal.** A truncated turn ends the run even if it requests an expansion: 1 send, 0 expansions, INVALID. Usage and truncation are preserved in replay.
4. **S2-only comparative criterion.**
   - `scoring.criterion` raises unless both arms are N = 50 and N_ans = 20. The coverage floor is the frozen 14, and the token check needs exactly 150 per-run observations per arm.
   - The `expected_runs` override is removed. S1 stays feasibility-only (`stage_gate`).
5. **A projection bound to C.** `arm_oracle(o, arm, package)` derives A's inputs only after checking that kept equals the frozen C items exactly and that the store holds exactly the advertised handles. An altered kept list (including C4-03 with `inc:i7` changed) or store is refused.

- **Diagnostics:** `invalid_delta_B_minus_C` plus `invalid_by_observable_cause` (provider/runtime failure, truncation, malformed output).
- **Loader:** UTF-8.
- **Rerun:** `cli integrate` gives `ok`. Against the previous binding, only `source_sha256` and the digest changed. Case, oracle, prompt, store, task and order hashes are identical.

## Offline cost and call assumptions (no route authorized; nothing measured on a model)
- **Call ceilings:** per run, 1 call plus at most 2 expansions, so 3 calls. That gives S0 = 27, S1 = 270 and S2 = 1,350 calls (PF1 plan §8).
- **Prompt sizes:** the dev packages are about 1.2–2.4 KB `bytes_v1` per arm, measured locally. Model tokens are **not** measured; the stage token cap is a configurable fail-closed setting (`Settings.max_total_tokens`).
- **Cost:** not computed. No priced route is authorized, and the director's AWS gate decides one later.

## Limitations
- The frozen #16 package is integrated offline (section above). The cases are synthetic and small; nothing has been shown to a model.
- Information equivalence is exact. Salience differences between the representations are inherent and not measured.
- The fake transport demonstrates the plumbing only; its outputs are not model behaviour and are never evidence.
- There is no CI for `pilot/`; the tests run locally.
