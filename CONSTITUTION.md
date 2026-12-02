# EpistemicDB Constitution

Version 0.1 — 2026-12-02 — founding proposal, subject to review and amendment.

## Preamble

Store not merely what an agent knows, but why it knows it, under what conditions it remains justified, and when it must reconsider. Our mission is to make the justification and continued validity of machine knowledge programmable, while maximizing reliably correct, useful answers per unit of total computational cost. EpistemicDB is a research project, not a predetermined database product.

## Article I — Epistemic integrity

1. Treat claims, evidence, observation receipts, provenance, dependencies, validation scopes and uncertainty as candidate first-class abstractions.
2. Distinguish truth, observed evidence, deterministic proof, empirical validation and unverified inference. Preserving an observation does not prove the conclusion drawn from it.
3. Never silently label stale, incomplete, unauthorized or unverified knowledge as verified. Fail closed when required coverage, authorization or validity cannot be established. Historical observations may be returned with explicit scope and status only when authorized.
4. Track counter-evidence and newly matching records, not merely changes to known identifiers. A claim that no employee has admin access may be invalidated by a newly added employee even when all previously observed records are unchanged. Predicate dependencies and continuous queries already address related problems; novelty is not presumed.

## Article II — Materiality and computational economy

A source change need not invalidate a conclusion. Prefer selective validation only when its declared guarantee is adequate and its total cost is favorable relative to alternatives. A change in an EC2 tag may be immaterial to an availability claim; loss of database redundancy may be material. Both depend on the actual claim and validation scope.

The research objective is to minimize expected total cost subject to explicit safety and answer-utility constraints. Count validation, retrieval, inference, coordination, storage, ingestion and maintenance costs where applicable. Measure latency, unsafe reuse, coverage, freshness, authorization, abstention and uncertainty. Refusing every answer is not success. Illustratively, if full derivation costs 10,000 tokens, validation 200 and successful reuse is 80%, expected cost is 2,200 tokens per request (78% savings versus full recomputation); this is a hypothetical model, not a benchmark or comparison against strong caching.

## Article III — Agent-native interfaces

Explore interfaces that retrieve, validate, recompute or abstain; expose evidence, versions, permissions, scope and validity status to agents. Optimize context and token use without hiding material uncertainty. Separate storage from knowledge validation where practical. Source adapters, a knowledge store, validation and integrity layers are conceptual options, not a committed architecture.

## Article IV — Consistency and distributed systems

CAP consistency (linearizability) is not epistemic validity. A linearizable store may contain false claims; older evidence may still justify a conclusion. CAP availability is not answer utility. Returning an abstention is not a way to evade the CAP trade-off for a verified-read contract.

The proposed preference for a future distributed verified-serving path is CP-oriented under partition and PC/EC under PACELC: prefer required consistency over availability during partitions and over latency when coordination is necessary in normal operation. This is a design hypothesis, not a system classification, adopted guarantee or theorem. Define operation-specific contracts and failure models before claiming CAP/PACELC properties. Unreachable authoritative sources cannot be assumed current; valid snapshot or lease guarantees may permit bounded reuse. Historical serving has a distinct contract.

Consider ACID-oriented claim publication, provenance and validity transitions; asynchronous revalidation and eventually consistent auxiliary indexes only where they cannot violate the exposed guarantee. No storage engine, replication protocol or ACID/BASE implementation is mandated.

## Article V — Scientific discipline

E001 tests whether execution-derived observation receipts and materiality-aware validation reduce total investigation cost at matched correctness, freshness and authorization. Compare fairly against strong TTL, prompt-cached recomputation, query-result caching and exact query replay. Treat prior art in truth maintenance, provenance, incremental view maintenance, predicate dependencies and caching as serious alternatives. Do not claim novelty or superiority without evidence.

Use fixed preregistered workloads, uncertainty reporting, resource accounting, independent review and reproducible evidence. Preserve failures and negative results. Do not change confirmatory procedures or thresholds after exposure except through documented governance; distinguish exploratory from confirmatory evidence. The safety–utility–cost design space is a research framing, not a proven impossibility theorem.

## Article VI — Product and architecture neutrality

Evidence may justify stopping, narrowing, a library, gateway, database extension or independent engine. Choose technology for the research requirements rather than contributor familiarity. A new storage engine is justified only if evidence establishes a need that existing systems cannot adequately meet. Potential applications include cloud operations, research, security and decision support; these are hypotheses, not validated use cases.

## Article VII — Governance and amendments

The owner retains final authority; the director independently reviews and the engineering lead implements authorized work. The [Director Desk](https://github.com/purushpsm147/EpistemicDB/issues/1), [Master Tracker](https://github.com/purushpsm147/EpistemicDB/issues/2), approved protocols and explicit gate decisions govern execution. This constitution does not open gates, change budgets, authorize experiments, override permissions or supersede frozen protocols. No direct main pushes or self-approval/merge; follow repository controls.

Amend through a dedicated PR with the affected articles, rationale, supporting evidence, counterarguments, consequences for existing guarantees and protocols, and a version/date entry. Obtain independent review and owner ratification before adoption. Distinguish enduring principles from provisional hypotheses and measured findings. Preserve prior versions in Git history; do not retroactively rewrite experimental commitments. Revisit after major research gates or when contradictory evidence warrants it.

## Amendment history

- v0.1 (2026-12-02): Founding proposal; epistemic integrity, materiality, agent-native economics, provisional consistency preferences, research neutrality and amendment governance. No empirical superiority or distributed guarantee established.
