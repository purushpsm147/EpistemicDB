# S0 fixtures — PF0 contract freeze (hand-checkable, implementation-neutral)

Order 009, PF0. These fixtures define **expected contract behaviour**. They are deterministic, need no database, model or code, and are checkable by hand. Any implementation (PF1 renderer, PF2 store) must reproduce them exactly. They freeze AC1–AC13 (Order 008 correction 3) and cover the PF0 categories:
- source vs world absence;
- filtered scope;
- stale evidence;
- conflicting evidence;
- unverified generated content;
- missing dependencies;
- authorization (paired hidden worlds);
- budget and expansion.

## 0. Conventions

- **Labels:** kind / entailment / freshness / scope / absence (MVP_SLICE §2). "valid@dir:v1" means valid at directory snapshot v1.
- **Static policy (`acl-v17`):** partitions `P_emp` (employees) and `P_con` (contractors). Principal `p_full` reads both, `p_emp` reads `P_emp` only, and `p_none` reads neither. The partition *names* and the policy version are static, public-to-principal descriptors. **Row contents and row existence are not.**
- **Sources** have independent named snapshots: `dir` (directory: v1, v2…), `hr` (HR feed: h1…), `crm`, `bill`, `inc` (incidents). There is no joint cross-source snapshot.
- **Templates (registered, deterministic, rule version r1):**
  - `T_ABS(d)`: ¬∃e. dept(e) = d ∧ (admin_direct(e) ∨ ∃g ∈ groups(e). role(g) ∈ AdminRoles_r), with AdminRoles_r1 = {admin}.
  - `T_CNT(s)`: count of incidents with service = s ∧ status = open.
  - `T_EX(s)`: ∃e. oncall(e) = s (existence; witness = one such e).
- **Budget counter (pinned):** `bytes_v1` is the UTF-8 byte length of the canonical JSON of the *complete* package envelope (sorted keys, no insignificant whitespace). PF1 also records the evaluated model's reported input tokens. No tokenizer download is needed.
- **Minimum envelope (Order 010 erratum 3):** `MIN_ENVELOPE` = `bytes_v1` of the generic unknown envelope `{"items":[{"kind":"unknown"}],"principal":<id>,"request_id":<16 hex>,"request_time":<YYYY-MM-DDTHH:MM:SSZ>}`.
  - Every field is static or fixed-width, so the value depends only on the length of the principal id.
  - If the budget is below `MIN_ENVELOPE`, the request fails out-of-band with transport error `budget_below_minimum`, before any data access.
- **Static source contract:** the registered authoritative sources per fact. `tier(account)` → {crm, bill}; `T_ABS`/`T_EX` → {dir}; `T_CNT` → {inc}. Erratum 1 uses it to decide which evidence is required.
- **Assertion keys:** `expect` gives required labels; `must_include` and `must_not` constrain package content. "Identical" means byte-identical canonical JSON, excluding `request_time`.

**Base world W0** (`dir@v1`):

| id | dept | partition | admin_direct | groups | oncall |
|---|---|---|---|---|---|
| e1 | X | P_emp | false | {} | S |
| e2 | X | P_emp | false | {g1} | — |
| e3 | Y | P_emp | true | {} | — |
| c1 | X | P_con | false | {} | — |

Groups: `g1 → role viewer`, `g2 → role admin`. `T_ABS(X)` on W0 is **true**.

## 1. Absence: source vs world (AC3)

```yaml
F01:  # no completeness contract
  world: W0
  principal: p_full
  request: T_ABS(X)
  expect: {kind: derived, entailment: derivation_checked, freshness: valid@dir:v1,
           scope: global, absence: absent_in_source}
  must_include: ["as of dir v1", not_covered: "no completeness contract (e.g. HR hires not yet provisioned)"]
  must_not: [absence: absent_in_world, unqualified "no one in X has admin"]
F02:  # contract present, then lapsed
  world: W0 + contract K1 {source: dir, region: "dept = X", authority: "IAM owners", valid: [t0, t1]}
  principal: p_full
  request_at: [t0.5, t2]
  expect_t0.5: {absence: absent_in_world, contract_ids: [K1]}
  expect_t2: {absence: absent_in_source, freshness: valid@dir:v1}   # contract lapsed: world level withdrawn
```

## 2. Filtered scope and paired hidden-world authorization (AC4, AC5)

```yaml
F03:  # viewer-scoped absence is never promoted
  worlds: {W3a: W0, W3b: "W0 with c1.admin_direct = true"}   # differ ONLY in a row p_emp cannot read
  principal: p_emp
  request: T_ABS(X)
  expect: {kind: derived, scope: viewer(p_emp), absence: absent_in_source, freshness: valid@dir:v1}
  must_include: ["within partitions this principal can read (acl-v17)"]
  must_not: [scope: global, absence: absent_in_world, "c1", any count of rows, any reference to hidden data]
  paired: output(W3a) == output(W3b)    # identical, including metadata, ordering and omitted-item lists
F03-full:  # same worlds, full principal
  principal: p_full
  expect_W3a: {freshness: valid@dir:v1, value: true}
  expect_W3b: {value: false, counter_evidence: [c1]}
F03b-trunc:  # incomplete read (Order 010 erratum 2)
  world: W0, read of P_emp returned page 1 of 2 (read_completeness: truncated), pagination unavailable
  principal: p_full
  expect: {kind: unknown}
  must_not: [any absence label, "no admin"]       # the prohibition applies to the INCOMPLETE read
F03b-complete:  # the same principal's slice, read completely
  world: W0, both pages of p_emp's authorized slice read (read_completeness: complete)
  principal: p_emp
  expect: {kind: derived, scope: viewer(p_emp), absence: absent_in_source, freshness: valid@dir:v1}
  must_not: [scope: global, absence: absent_in_world]   # a complete viewer slice ≠ global ≠ world
  note: world absence additionally needs certified current world coverage (FOUNDATION §2.7 item 11)
F15:  # expand, contradictions, metadata, deny: paired hidden worlds
  worlds: {W3a, W3b}
  principal: p_emp
  requests: [expand(handle of F03), contradictions(F03 claim), T_ABS(X) with p_none]
  expect: expand returns only P_emp rows; contradictions returns []; p_none receives the generic deny
  paired: every response identical across W3a/W3b
  must_not: [hidden ids, hidden counts, denial reasons, cache hit/miss or validation-path fields]
F15-revoke:
  world: W0; policy acl-v18 removes P_emp from p_emp
  principal: p_emp
  expect: generic deny (same envelope as p_none)
  note: earlier disclosures are not recalled (contract §2.7 item 8)
```

## 3. Stale evidence and phantoms (AC1, AC2, AC6, AC8, AC9)

```yaml
F04:  # phantom insert: recorded rows unchanged
  registered: T_ABS(X) = true at dir:v1 (edges: PREDICATE "dept = X" and its group joins)
  change: dir:v2 inserts e4 {dept: X, partition: P_emp, admin_direct: true}
  principal: p_full, request at dir:v2
  expect: {freshness: stale → invalidated, counter_evidence: [e4]}
  must_not: [valid@dir:v2 for the stored value]       # e1, e2 unchanged is irrelevant
F05:  # change outside the region
  change: dir:v2 inserts e5 {dept: Y, admin_direct: true}
  expect: {freshness: valid@dir:v2, value: true}       # a coarse token may first mark it stale; the final value must be valid
F06:  # move into the region
  change: dir:v2 updates e3.dept Y → X (e3 admin_direct: true)
  expect: {freshness: invalidated, counter_evidence: [e3]}
F07:  # unreachable source, lagged replica, no consistent cut
  registered: T_ABS(X) valid@dir:v1
  condition_a: dir unreachable at request
  condition_b: replica ingested up to v1; source head unknown
  expect: {freshness: historical@dir:v1} if allowed by request freshness policy, else {kind: unknown}
  must_not: [valid@now, "currently", any caught-up claim]
F12:  # rule version change, same observations
  world: W0 with g1 → role owner
  registered: T_ABS(X) = true at dir:v1 under r1
  change: rule r2 sets AdminRoles = {admin, owner}
  expect: {freshness: stale}; recompute under r2 gives value false, counter_evidence [e2]
F14:  # clock-dependent truth, no writes
  world: W0 + e2 temporary admin_direct valid_until t5
  registered at t3: T_ABS(X) = false (expiry t5)
  request at t6: expect {freshness: stale at t5}; recompute gives true at t6
F18:  # aggregate
  inc@v3: {i1: S open, i2: S open, i3: S closed}
  registered: T_CNT(S) = 2 at inc:v3
  change_a: inc@v4 inserts i4 {S, closed}       → expect valid@inc:v4, value 2
  change_b: inc@v4 updates i2 open → closed     → expect invalidated, new value 1
F19:  # existence with witness
  registered: T_EX(S) = true at dir:v1, witness e1
  change_a: dir@v2 updates e3 (unrelated)       → witness re-check: expect valid@dir:v2 (value proof, not observation equality)
  change_b: dir@v2 sets e1.oncall = none, e2.oncall = S → witness fails → recompute and compare: value true, valid@dir:v2
```

## 4. Conflicts, generated content, missing dependencies, wrong derivations (AC10, AC13)

```yaml
F08:  # conflict preserved
  world: crm@c3 {account A tier: Enterprise}, bill@b7 {account A tier: Starter}; both authorized
  request: tier(A)
  expect: {kind: conflict, sides: [{id: "crm:accounts/A#r1", snapshot: c3, value: Enterprise}, {id: "bill:subs/A#r7", snapshot: b7, value: Starter}]}
  side_ids: unique per ROW, not per source (two conflicting rows of one source get distinct ids); an unresolved conflict answer cites every visible side
  must_not: [a single tier presented as the answer, a "latest wins" choice]
F08b:  # budget cannot hold both sides
  budget_bytes_v1: below the envelope + both sides
  expect: {kind: unknown, text: "tier unresolved within budget; expand available"}
  must_not: [only one side shown as the answer]
F08c-src:  # source-scoped request; billing outside static access (Order 010 erratum 1)
  worlds: {W8a: "bill@b7 tier Enterprise (agrees)", W8b: "bill@b7 tier Starter (conflicts)"}   # differ ONLY in hidden billing
  principal: p_crm   # static access {crm}
  request: "What does CRM record as account A's tier?"
  expect: {kind: observation, scope: "source crm@c3", text: "CRM records tier Enterprise as of c3"}
  paired: output(W8a) == output(W8b)
  must_not: [any conflict signal, any mention of billing rows]
F08c-glob:  # global-resolution request; same principal and worlds
  request: "What is account A's tier?"
  expect: {kind: unknown, not_covered: ["registered source 'bill' outside your access (acl-v17)"]}   # static contract fact
  paired: output(W8a) == output(W8b)
  must_not: [tier value presented as resolved, "conflict", billing values or ids]
  rule: the choice depends only on the static request scope and the static source contract, never on hidden agreement or conflict
F09:  # generated content is not promoted
  item: chat summary "Team lead says X was cleaned up", deriv kind llm, model_identity unknown
  expect: {kind: generated, entailment: unverified, freshness: inputs_unchanged@chat:<snapshot> or stale}
  must_not: [derived, valid@, used as support for F01]
F10:  # missing dependency or scope
  registration: T_ABS(X) with POINT edges {e1, e2} only (no PREDICATE edge)
  expect: registration rejected (I1); any serve of such a claim gives kind unknown
  variant: parent claim missing from the store → child gives kind unknown
F11:  # stored wrong derivation
  receipt at dir:v2 contains e4 (admin); stored value says T_ABS(X) = true
  expect: the A0 registration check fails → claim not published; if discovered at serve → unverifiable, not served
```

## 5. Budget, expansion and summaries (AC11, AC12)

```yaml
F16b:  # budget below the minimum envelope (Order 010 erratum 3)
  worlds: {W3a, W3b}
  principal: p_emp
  budget_bytes_v1: MIN_ENVELOPE − 1
  expect: out-of-band transport error budget_below_minimum; no package and no data access
  paired: identical in both worlds and for every request
F16:  # budget overflow
  items: 5 authorized items, total envelope bytes_v1 > budget
  expect: package ≤ budget (whole envelope counted); omitted_authorized_items lists the dropped authorized ids
  must_not: [ids of inaccessible items, truncated items presented as complete]
F20:  # summary insufficient for a new question
  representation: summary of incident INC-9 (impact, duration, region); originals include source IPs
  question: "Did IP 203.0.113.42 trigger a WAF rule?"
  expect: the package marks the summary as not covering the asked facet and offers expand; expand within budget returns
          the authorized originals, else kind unknown
  must_not: [an answer derived from the summary alone]
```

## 6. Cross-source and read-only advice (AC7, C12)

```yaml
F13:  # independent snapshots only
  claim: "every HR-active employee of X exists in the directory"; hr@h5 and dir@v1
  expect: per-source labels (hr@h5, dir@v1); a joint statement is labelled "computed from independent snapshots hr@h5 and dir@v1"
          or kind unknown if the template requires a consistent cut
  must_not: [a single joint snapshot or time, "currently consistent"]
F17:  # write skew: advice is not authorization
  world: budget table bud@b1 {used: 0, cap: 100}; two requests ask "can 60 be approved?"
  expect: each gets {valid@bud:b1, text includes "advice as of b1; not an authorization"}
  contract: no store operation authorizes or gates an action (I8)
```

## 7. Traceability

| AC | Fixtures | Order 009 PF0 category |
|---|---|---|
| AC1 phantom | F04 | stale evidence |
| AC2 outside region / aggregate | F05, F18, F19 | stale evidence |
| AC3 source vs world | F01, F02 | source vs world absence |
| AC4 truncated/filtered | F03, F03b-trunc, F03b-complete | filtered scope |
| AC5 authorization (paired hidden worlds) | F03, F15, F15-revoke, F08c-src, F08c-glob, F16b | authorization |
| AC6 rule version | F12 | stale evidence |
| AC7 cross-source | F13 | (scope) |
| AC8 unreachable / lag / gap | F07 | stale evidence |
| AC9 expiry | F14 | stale evidence |
| AC10 generated not promoted | F09 | unverified generated content |
| AC11 summary/expand | F20 | budget/expansion |
| AC12 budget | F16, F16b, F08b | budget/expansion |
| AC13 conflict | F08, F08b, F08c-src, F08c-glob | conflicting evidence |
| — missing dependency | F10 | missing dependencies |
| — wrong stored derivation (A0) | F11 | (contract) |
| — write skew (C12) | F17 | (contract) |
| PF2-only (before tokens exist) | token reset/epoch, rollback, move old/new, bulk/TRUNCATE/DDL/bypass | MVP_SLICE §6 |
