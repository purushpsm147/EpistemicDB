# FOUND-01 — Buildable path: schema, API, LLM contract, MVP and first vertical slice

This document is the companion to `FOUNDATION.md` (definitions §2, decision DR-01 §5). It is design only and is **not** authorization to build. Any implementation requires a later explicit order.

## 1. Minimal logical schema (PostgreSQL realization of the formal core)

```sql
-- Sources and their declared regimes (FOUNDATION §2.1)
source(source_id PK, kind TEXT, versioning TEXT CHECK (versioning IN ('snapshot','token','current')),
       adapter TEXT, schema_version TEXT)
completeness_contract(contract_id PK, source_id FK, region_predicate TEXT, authority TEXT,
       valid_from TIMESTAMPTZ, valid_to TIMESTAMPTZ)          -- an input, never inferred

-- Receipted reads; empty results are observations too (§2.2)
observation(obs_id PK, source_id FK, query_text TEXT, query_hash BYTEA, params JSONB,
       snapshot TEXT,               -- version, token value, or read time for 'current'
       read_completeness TEXT CHECK (read_completeness IN ('complete','truncated','filtered','unknown')),
       principal TEXT, result_hash BYTEA, result_ref TEXT, row_count INT, acl_version TEXT,
       observed_at TIMESTAMPTZ)

derivation(deriv_id PK, kind TEXT CHECK (kind IN ('sql','rule','checker','llm','human')),
       version TEXT, code_hash BYTEA, deterministic BOOL)

claim(claim_id PK, statement TEXT, formal_expr TEXT NULL,        -- phi_c, e.g. a boolean SQL query
       kind TEXT CHECK (kind IN ('observation','derived','hypothesis','generated','conflict','unknown')),
       value JSONB, deriv_id FK, scope_obs BIGINT[],            -- Q_c as observation ids
       world_scope TEXT CHECK (world_scope IN ('source','contract')), contract_ids BIGINT[],
       expiry TIMESTAMPTZ NULL, uncertainty JSONB,              -- {type: none|interval|estimate|unknown, ...}
       created_by TEXT, created_at TIMESTAMPTZ)
claim_dependency(claim_id FK, depends_on FK)                   -- derived-of-derived
validation_event(event_id PK, claim_id FK, at TIMESTAMPTZ,
       method TEXT CHECK (method IN ('replay','token','witness','materiality','recompute','checker')),
       outcome TEXT CHECK (outcome IN ('valid','invalidated','unverifiable')),
       snapshot TEXT, cost_tokens INT, cost_ms INT, counter_evidence_ref TEXT NULL)
representation(rep_id PK, target_kind TEXT, target_id BIGINT, level TEXT, tokens INT, text TEXT,
       expands_to BIGINT[])                                    -- Prop. 3.1: always linked to originals
embedding(rep_id FK, vec VECTOR)                               -- pgvector, recall only; never a validity signal
```

**Invariants (implementation-neutral).**
- **I1** A claim with kind `derived` has a deterministic `deriv_id` and non-empty scope observations, all `complete`.
- **I2** No serve returns status `valid` unless a validation event at the serve snapshot (or an unchanged-token check) satisfies Theorem 1's A1–A6. Otherwise the status is `stale`, `historical@σ`, `unverifiable` or `unknown`.
- **I3** `world_scope = 'contract'` requires every scope region to be covered by a contract valid at the snapshot.
- **I4** Claims of kind `generated` are never promoted except through a checker or a registered derivation.
- **I5** Authorization is evaluated per serve over Reg(Q_c) ∪ the representation's sources. If anything is unreadable, the result is deny [POL].
- **I6** Claim publication, its observations and its first validation event commit atomically.

## 2. Validity state machine

```
proposed ──derive/check──▶ valid@σ ──token change │ expiry │ ver(f) change │ contract lapse──▶ stale
stale ──replay/token/materiality ok──▶ valid@σ'      stale ──replay shows change──▶ invalidated (+counter-evidence)
stale ──source unreachable │ feed gap │ truncated │ filtered──▶ unverifiable  (serve only as historical@σ, if authorized)
generated ──checker accepts──▶ derived/valid@σ        generated ──checker rejects──▶ rejected
any ──conflict detected──▶ adds conflict item (does not silently overwrite)
```

## 3. Operations

| Operation | Signature (sketch) | Semantics |
|---|---|---|
| `ingest` | `ingest(source, query, params, principal) → obs_id` | Executes or records a read and stores a receipt with read-completeness |
| `assert_claim` | `assert_claim(statement, formal_expr?, derivation, scope_obs[], world_scope) → claim_id` | Checks I1/I3/I4; kind follows from the derivation |
| `recall` | `recall(task, budget_tokens, principal, freshness: 'verified' \| 'labelled_historical_ok') → ContextPackage` | Ranks by task relevance (vector + structured filters); validates per policy; fits the budget; attaches expand handles |
| `verify` | `verify(claim_id, policy) → Status` | Cheapest sound validator first (token → witness → replay), else recompute or abstain |
| `invalidate` | triggered by token change, feed gap, `ver(f)` change or contract lapse | Moves the claim to `stale`; does not delete it |
| `expand` | `expand(handle, budget) → items` | Returns originals or finer representations |
| `contradictions` | `contradictions(claim_id, principal) → items` | Counter-evidence rows from replay diffs, plus conflicting claims |

Abstention is an **output status** (`unknown`, `unverifiable`, deny), not an operation.

## 4. LLM-facing contract (context package)

```json
{"budget_tokens": 1200, "principal": "agent:audit-bot", "as_of": "2026-12-04T10:00Z",
 "items": [
  {"id": "c:4411", "kind": "derived", "status": "valid@directory:v812",
   "text": "No employee in dept X has an admin role (directly or via groups).",
   "scope": "directory: employees(dept='X'), group_members, role_bindings, role_implies",
   "world_scope": "source", "not_covered": "HR hires not yet provisioned",
   "basis": ["obs:9001", "obs:9002", "obs:9003", "obs:9004"], "expand": "x:4411"},
  {"id": "c:4398", "kind": "generated", "status": "unverified",
   "text": "Team lead says X was cleaned up last week.", "expand": "x:4398"},
  {"id": "u:17", "kind": "unknown",
   "text": "Contractor partition of X not readable by this principal; claim scope excludes it."}
 ],
 "instructions": "status valid@σ means re-checked against the source at σ within 'scope'; it is not a statement about the world outside 'scope'. Cite item ids. Do not treat 'generated' items as facts."}
```

**Query examples.**
- `recall(task="Is anyone in X an admin?", budget=1200, principal=p)` → the package above, with one token read per scope region.
- After a hire, `verify(c:4411)` → token changed → replay → `invalidated` with `counter_evidence_ref = directory:employees/e913`.
- `contradictions(c:4411)` → `[obs row e913 (admin via group G7)]`.
- `recall(..., freshness='labelled_historical_ok')` during a directory outage → `historical@v812`, never `valid@now`.

## 5. Staged MVP: existing components vs custom engine

| Stage | Content | Components | Custom engine? |
|---|---|---|---|
| S0 — paper fixtures | 12 hand-checkable scenarios (§6) as YAML with expected statuses | none | no |
| S1 — vertical slice (§7) | Schema + gateway library + 3 adapters + context compiler; deterministic derivations; scripted agent | PostgreSQL, pgvector, triggers for region tokens, Python | no |
| S2 — LLM in the loop | Real agent on the S1 workload; checker-backed claims; typed uncertainty; conflicts | + an LLM API (**needs spend approval**) | no |
| S3 — product decision | Library vs gateway service vs database extension, from measured bottlenecks | — | only if S1/S2 show a need existing systems cannot meet (Constitution Art. VI) |

## 6. Implementation-neutral acceptance criteria and cheap tests

Every test is a hand-checkable fixture with ≤ 10 rows. It should pass against *any* implementation.

| AC | Fixture | Expected |
|---|---|---|
| AC1 | Absence claim; recorded rows unchanged; new matching row inserted (C1) | `stale` → `invalidated`, with counter-evidence = new row |
| AC2 | Same, insert outside the predicate region | stays `valid` (token per region, or replay unchanged) |
| AC3 | Absence from a source without a contract (C2) | `world_scope='source'`, with a `not_covered` note; never a world-level claim |
| AC4 | Read with `filtered` / `truncated` (C3) | cannot support `derived` absence → `unknown` / recompute with pagination |
| AC5 | Principal lacking a scope region (C4) | deny; no validity bit leaks |
| AC6 | Rule version change (C5) | `stale`; recompute under the new version |
| AC7 | Two-source claim read across an update (C6) | snapshot reads or recompute; never a mixed-state `valid` |
| AC8 | Change-feed gap (C7) / source down (C8) | `unverifiable`; `historical@σ` only if allowed and authorized |
| AC9 | Time-dependent claim crossing expiry (C11) | `stale` at expiry |
| AC10 | LLM-generated claim with no checker (C10) | stays `generated`; never `valid` |
| AC11 | Summary missing a detail needed by a new question (Prop. 3.1) | compiler expands to originals within budget, or reports `unknown` |
| AC12 | Budget B | package ≤ B tokens; dropped items are listed by id |

**End-to-end comparison (S1 workload).** Arms:
- (a) plain vector RAG over documents and stored summaries;
- (b) plain SQL agent (re-derive every time);
- (c) exact replay of the recorded scope queries;
- (d) TTL;
- (e) A-on-C.

Report CUAT, unsafe-serve, warranted and unwarranted abstention, latency, and evidence faithfulness (`FOUNDATION §3.4`). **Expected and acceptable outcome:** (b) matches (e) on correctness, so (e) must win on cost or latency, or on scope labelling, to justify itself.

## 7. First vertical slice (proposal; bounded estimates)

**Scenario:** privilege audit + incident lookup ("who has admin in X?", "is service S's database without a replica?", "which open incidents touch S?"). Three sources:
- a PostgreSQL directory with region-token triggers (`token` regime);
- a mock REST inventory with ETags (`snapshot`-like);
- a markdown runbook folder with content hashes.

| # | Task | Estimate |
|---|---|---|
| T1 | Schema + invariants I1–I6 as constraints/tests | 1 day |
| T2 | Adapters: Postgres (region tokens via triggers), REST (ETag), docs (hash) | 1.5 days |
| T3 | Validators: token, witness, replay; recompute fallback; state machine | 1.5 days |
| T4 | Context compiler: ranking (pgvector + filters), budget fit, expand handles, status labels | 1.5 days |
| T5 | Fixtures AC1–AC12 + scripted (non-LLM) agent workload of ~50 tasks with an oracle | 1.5 days |
| T6 | Baselines (a)–(d) and the cost ledger | 1 day |

**Total:** about 8 engineering days. Local CPU only, no GPU, < 1 GB, **$0** (no LLM calls in S1). S2 LLM runs need separate spend approval.

**Stop / simplify triggers (decide after S1, or S2 for the starred items).**
- **ST1.** If < 50% of the workload's recurring questions can be expressed as templates with declared scope → drop claim validation; keep receipts + context compiler (provenance labelling only).
- **ST2.** If token validation is not cheaper than replay for most templates → drop tokens; replay only.
- **ST3.** If CUAT(e) ≤ CUAT(b or c) at matched unsafe-serve on the S1 workload → stop claim reuse; keep scope labels if users value them [EMP].
- **ST4 \*.** If LLM consumers ignore status labels (measured as citing `generated` items as facts at similar rates with and without labels) → fix the compiler format once; if there is still no effect, stop.
- **ST5.** If no source in target workloads exposes tokens, snapshots or completeness contracts → the product reduces to labelled re-derivation; do not build validators.

## 8. What needs empirical verification, and what to defer

- **[EMP] in S1/S2:**
  - real reuse validity rate p;
  - C_v / C_r by template and access path;
  - formalization rate of real questions;
  - whether labels change LLM behaviour;
  - receipt overhead.
- **Defer:**
  - probabilistic query evaluation (B);
  - cross-source consistent cuts beyond single-source snapshots;
  - distributed serving (CAP/PACELC; Constitution Art. IV);
  - automatic materiality-predicate synthesis;
  - natural-language → φ_c translation quality studies (H-R2).
