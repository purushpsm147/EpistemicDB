# FOUND-01 — Contract, schema and product-foundation milestones (PF0–PF4)

This document is the companion to `FOUNDATION.md` (definitions §2, scope/authorization contract §2.7, DR-01 §5). **It is design only and is not authorization to build or run anything.**
- Revised per Order 008 (binding corrections) and Order 009 (utility-first sequencing).
- The S1/S2 ordering of the previous revision is **replaced** by PF0–PF4 (§5). The previous text is preserved in git history.
- PF0 fixtures: `S0_FIXTURES.md`. PF1 plan: `PF1_PILOT_PLAN.md`.

## 1. Minimal logical schema (PF2 realization of the contract)

```sql
-- Sources, regimes and completeness (FOUNDATION §2.1, AM1)
source(source_id PK, kind TEXT, versioning TEXT CHECK (versioning IN ('snapshot','token','current')),
       schema_version TEXT, token_epoch BIGINT NULL)            -- epoch changes on restore/reset/wrap (Part II §1)
replica_watermark(source_id FK, source_version TEXT, ingested_upto TEXT, observed_at TIMESTAMPTZ) -- K-ingest
completeness_contract(contract_id PK, source_id FK, region_predicate TEXT, authority TEXT,
       valid_from TIMESTAMPTZ, valid_to TIMESTAMPTZ)            -- K-world: an input, never inferred
policy_region(region_id PK, source_id FK, descriptor TEXT, policy_version TEXT) -- STATIC descriptors only (AM4)

-- Immutable canonical receipts (A0, AM9); empty results are observations too
observation(obs_id PK, source_id FK, query_text TEXT, params_canonical JSONB, semantics JSONB, -- bag/set, order, NULL, collation, tz
       snapshot TEXT NOT NULL,                                  -- named source snapshot (version or token epoch:value)
       read_completeness TEXT CHECK (read_completeness IN ('complete','truncated','filtered','unknown')),
       principal TEXT, policy_version TEXT, result_canonical BYTEA, result_hash BYTEA, -- hash = collision-resistance assumption
       observed_at TIMESTAMPTZ)

derivation(deriv_id PK, kind TEXT CHECK (kind IN ('sql','rule','checker','llm','human')),
       template_id TEXT, code_hash BYTEA, schema_version TEXT, params_canonical JSONB,
       model_identity TEXT NULL,                                -- immutable snapshot id or 'unknown'; never a floating alias (AM7)
       prompt_hash BYTEA NULL, deterministic BOOL)

claim(claim_id PK, statement TEXT, formal_expr TEXT NULL,
       kind TEXT CHECK (kind IN ('observation','derived','hypothesis','generated','conflict','unknown')),
       entailment TEXT CHECK (entailment IN ('derivation_checked','checker_accepted','unverified')),
       value JSONB, deriv_id FK,
       scope_kind TEXT CHECK (scope_kind IN ('global','viewer')), scope_principal TEXT NULL, -- AM2
       policy_version TEXT, schema_version TEXT,
       absence_level TEXT NULL CHECK (absence_level IN ('absent_in_source','absent_in_world')), -- AM1
       contract_ids BIGINT[], expiry TIMESTAMPTZ NULL, uncertainty JSONB,
       created_by TEXT, created_at TIMESTAMPTZ)
dependency_edge(claim_id FK, edge_type TEXT CHECK (edge_type IN ('POINT','PREDICATE')), -- AM9
       obs_id FK, source_id FK, region_ids BIGINT[])            -- static policy regions covered
claim_parent(claim_id FK, parent_claim_id FK)
validation_event(event_id PK, claim_id FK, at TIMESTAMPTZ,
       method TEXT CHECK (method IN ('replay','token','witness','materiality','recompute_compare','checker')),
       outcome TEXT CHECK (outcome IN ('valid','invalidated','unverifiable')),
       snapshot TEXT, cost_tokens INT, cost_ms INT, counter_evidence_obs BIGINT NULL)
representation(rep_id PK, target_kind TEXT, target_id BIGINT, level TEXT, text TEXT,
       expands_to BIGINT[])                                     -- Prop. 3.1: always linked to originals
-- optional, PF2+ only when retrieval needs it: embedding(rep_id FK, vec VECTOR) -- never a validity signal
```

**Invariants (implementation-neutral).**
- **I1** A claim with kind `derived` has a deterministic derivation, non-empty `PREDICATE`/`POINT` edges, and all scope observations `complete`. **Registration recomputes or checks v from the canonical receipts (A0).**
- **I2** No serve returns `valid@σ` unless Theorem 1's A0–A6 hold at σ (validators per FOUNDATION §2.3). Otherwise the label is `stale`, `historical@σ`, `unverifiable` or `unknown`.
- **I3** `absence_level = 'absent_in_world'` requires contracts covering every scope region, valid at σ. `absent_in_source` requires `complete` reads at a named snapshot. A replica claim additionally needs K-ingest correspondence.
- **I4** A `viewer` claim is never served as `global` and never carries `absent_in_world`. Scope, policy version and schema version are part of claim identity (AM2).
- **I5** Kind `generated` is never promoted except through a checker or a registered deterministic derivation. `inputs_unchanged@σ` is a freshness label only (AM11).
- **I6** Serve-time authorization follows FOUNDATION §2.7 in full: static descriptors; transitive reauthorization of dependencies, representations, handles, metadata and cached responses; generic indistinguishable deny/unknown; no hidden ids/counts/reasons/diagnostics; principal-partitioned reuse.
- **I7** Claim publication, its receipts and its first validation event commit atomically.
- **I8** Serving is read-only advice, `valid@σ` (a named snapshot). No external action is gated by a claim (C12).
- **I9** Conflicting evidence is preserved. If the authorized budget cannot carry all required competing evidence, the output is a qualified `unknown` (AM12).

## 2. Labels (separate axes) and transitions

| Axis | Values |
|---|---|
| kind | observation, derived, hypothesis, generated, conflict, unknown |
| entailment | derivation_checked, checker_accepted, unverified |
| freshness | `valid@σ`, `stale`, `historical@σ`, `inputs_unchanged@σ` (generated only), `unverifiable` |
| scope | `global`, `viewer(p)`, with source ids and named snapshots per source (no fabricated joint snapshot) |
| absence | `absent_in_source@σ`, `absent_in_world` (contract), none |

```
registered (A0 check) ──▶ valid@σ ──token/replay change │ expiry │ ver(f) change │ contract lapse │ policy/schema change──▶ stale
stale ──replay equal / direct value proof──▶ valid@σ'     stale ──replay differs──▶ invalidated (+authorized counter-evidence only)
any ──source unreachable │ feed gap │ epoch change │ truncated │ filtered │ no consistent cut──▶ unverifiable → historical@σ (if authorized) or unknown
generated ──checker accepts──▶ derived (checker_accepted)   generated ──inputs unchanged──▶ inputs_unchanged@σ (entailment stays unverified)
```

## 3. Operations (declarative: the agent owns planning)

| Operation | Semantics |
|---|---|
| `ingest(source, query, params, principal)` | Executes or records a read and stores an immutable canonical receipt with read completeness and named snapshot |
| `assert_claim(statement, formal_expr?, derivation, edges, scope_kind)` | Checks I1/I3/I4/I5. Kind and entailment follow from the derivation |
| `recall(question, budget, principal, freshness)` | Returns an authorized package that fits the budget. Items are labelled on every axis and carry expand handles. Over-budget **authorized** items are listed as omitted; inaccessible items are never mentioned |
| `verify(claim_id, principal)` | Cheapest sound validator first (Part II §6). Otherwise recompute and compare, or `unverifiable` |
| `expand(handle, budget, principal)` | Reauthorizes, then returns originals or finer representations |
| `contradictions(claim_id, principal)` | Returns only *authorized* conflicting evidence. Never signals unauthorized conflicts |

Abstention is an **output label** (`unknown`, `unverifiable`, deny), not an operation. **Not in v1:** planner, investigation policy, probabilistic engine, materiality synthesis (Order 009 boundary).

## 4. LLM-facing package (corrected example)

The previous example presented "no employee in X has admin" as a source-wide claim while the contractor partition was unreadable, and it listed that gap as a data-dependent notice. Both are corrected below:

```json
{"request_time": "2026-12-04T10:00Z", "principal": "agent:audit-bot", "budget_bytes": 1600,
 "items": [
  {"id": "c:4411", "kind": "derived", "entailment": "derivation_checked",
   "scope": {"kind": "viewer", "principal": "agent:audit-bot", "policy_version": "acl-v17",
             "sources": [{"source": "directory", "snapshot": "v812"}]},
   "freshness": "valid@directory:v812", "absence": "absent_in_source",
   "text": "Within the directory partitions this principal can read (policy acl-v17), no employee of dept X holds an admin role directly or via groups, as of directory v812.",
   "not_covered": ["partitions outside this principal's access (policy acl-v17)", "HR hires not yet provisioned (no completeness contract)"],
   "expand": "x:4411"},
  {"id": "c:4398", "kind": "generated", "entailment": "unverified", "freshness": "inputs_unchanged@chat:2026-12-03",
   "text": "Team lead says X was cleaned up last week.", "expand": "x:4398"}
 ],
 "omitted_authorized_items": [],
 "instructions": "Labels are separate: 'valid@σ' means re-checked against the named source snapshot within 'scope'; it is not a statement about the world or about data outside your access. Treat 'generated' items as unverified assertions. Cite item ids."}
```

Notes:
- `request_time` is the request time, not a freshness claim. Each source carries its own snapshot (AM8).
- The `not_covered` entries name only static policy facts (a policy version) and contract facts. They are identical whether or not hidden rows exist.
- Budget is counted over the complete serialized package with a pinned counter (`S0_FIXTURES.md` §0). A budget below `MIN_ENVELOPE` fails out-of-band (FOUNDATION §2.7 item 10).
- Which competing evidence is required is decided from the static request scope and source contract only (FOUNDATION §2.7 item 4).

## 5. Product-foundation milestones (replacing S1/S2; Order 009)

| Milestone | Content | Entry | Exit |
|---|---|---|---|
| **PF0 — contract freeze** (this pass) | Definitions accepted by Order 008 + the Order 009 boundary; S0 hand-checkable fixtures (`S0_FIXTURES.md`) | Order 009 | Director acceptance closes the theory phase. No cosmetic review loops |
| **PF1 — real-LLM contract pilot** | Paired arms A/B/C on static synthetic fixtures with a thin renderer; no database or caching (`PF1_PILOT_PLAN.md`) | Explicit PF1 order, a permitted model route and caps | Pilot report against predefined criteria. If B matches C at matched utility and cost, simplify to a conventional metadata contract or revise the abstraction |
| **PF2 — minimal store** | One local PostgreSQL source, read-only scoped serving, 2–3 registered deterministic templates (existence/absence, aggregate), receipts/claims, **exact replay/recompute first**, compact context + expand, fail-closed authorization (§7). Tokens optional second, with every Part II §1 obligation. pgvector only if retrieval needs it | PF1 decision | All S0 fixtures + PF2 fixtures pass. Integration usefulness measured against strong baselines (§6) |
| **PF3 — economics** | Measure real reuse opportunities. Compare exact replay **with reuse**, TTL/prompt caching and recompute (AM14). Optimize only evidenced bottlenecks | PF2 | Measured cost/reliability map. Spending requires approval |
| **PF4 — architecture** | Choose library, gateway, extension or engine, and any distributed or probabilistic features, from workload evidence | PF3 | Decision record |

ENG-01 and the E001 G00–G05 record are unaffected. PF milestones are a separate product-foundation track.

## 6. Acceptance and baselines

- **Fixture-level correctness (frozen in PF0):** AC1–AC13 in `S0_FIXTURES.md`, including paired hidden-world authorization fixtures. These are deterministic and implementation-neutral, and are kept separate from empirical performance.
- **PF2-only fixtures, required before the corresponding feature exists:**
  - token reset/restore/wrap → epoch invalidation;
  - transactional rollback of a write and its bump;
  - move between regions (old and new bumped);
  - bulk/`TRUNCATE`/DDL/bypass → reject or epoch change.
- **Baselines for PF2/PF3 (AM14):**
  - exact replay **with reuse**;
  - a full-recompute oracle;
  - plain SQL;
  - RAG/TTL where comparable.

  All run on the identical task list, authorization and freshness requirements. Costs include maintenance, fallback, expansion and abstention.
- **Metric rules:** risk/coverage and utility metrics state their denominators and a minimum coverage. **Zero answered tasks never counts as safety or utility success.** AURC is used only once a meaningful ranking score exists (follow-up).

## 7. PF2 minimal store: cut-down task list, effort and caps (proposal; not authorized)

| # | Task | Estimate |
|---|---|---|
| T1 | Schema + invariants I1–I9 as constraints and tests; serving role without owner/`BYPASSRLS` | 1 day |
| T2 | One local PostgreSQL source adapter with snapshot reads; exact canonical replay | 1 day |
| T3 | 2–3 deterministic templates (existence/absence, count aggregate); A0 registration check; labels and transitions | 1 day |
| T4 | Context package renderer + expand with transitive reauthorization; pinned budget counter | 1.5 days |
| T5 | S0 fixtures as executable tests, plus paired hidden-world tests | 1.5 days |
| T6 | Baselines (replay with reuse, recompute oracle, plain SQL) + cost ledger | 1 day |
| T7 (optional, second) | Region tokens with all Part II §1 obligations + PF2-only fixtures | +1.5 days |

**Total:** about 7 engineering days, or about 8.5 with tokens. This is a planning estimate, not an authorization. **Proposed caps:**
- ≤ 2 CPU-hours total of test execution;
- ≤ 2 GB storage (local PostgreSQL + synthetic data);
- ≤ 4 GB RAM;
- no network beyond package registries;
- no LLM calls;
- $0.

## 8. Simplification triggers and hard stop

- **Hard stop (AM15, blocking):** any unauthorized disclosure, or any silently invalid, phantom or promoted claim, in any fixture or run. Stop and fix; this is never traded against savings.
- **Provisional simplification triggers** (hypotheses, not scientific thresholds; Order 008). The failure of one mechanism never stops the whole project.
  - **ST1:** < 50% of recurring questions fit templates with declared scope → keep receipts and labels, drop claim validation.
  - **ST2:** tokens not cheaper than replay → replay only.
  - **ST3:** no utility or cost gain at matched safety → simplify.
  - **ST4:** labels ignored by models (measured in PF1) → revise the format once, then simplify.
  - **ST5:** sources expose no snapshots or contracts → labelled re-derivation only.

## 9. Follow-ups (nonblocking; Order 008)

- AM6: materiality expressivity statement only; no certificate engine.
- AM8: optional hints (estimated expansion cost, per-source watermark/age).
- AM10: supersession and source retraction, distinct from viewer revocation.
- AM13: digest-on-read vs token-on-write, an empirical trade-off; no universal O(1) or zero-overhead claims.
- AM12 advanced: value-of-information expansion, prose conflict detection.
- Also deferred: multi-source consistency, the probabilistic engine, advanced materiality, and LLM cache economics (PF3).
