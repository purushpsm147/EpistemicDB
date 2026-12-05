# EpistemicDB

A research project exploring safe, economical reuse of agent-acquired knowledge. The long-term vision is an agent-native data system; the evidence may instead support a library, gateway or database extension. No claim of novelty or proven performance is made.

## First experiment (E001)
Can execution-derived observation receipts and materiality-aware validation reduce total investigation cost at matched correctness, freshness and authorization compared with strong TTL, prompt-cached recomputation and exact query replay baselines? Map the regimes where each approach wins. Exact replay is a serious candidate, not a straw man.

## Governance
Project owner: purushpsm147. ChatGPT is director and independent reviewer; Claude is research and engineering lead. GitHub issues, PRs and recorded gate decisions are the shared control plane. Only approved tasks may advance. Research and protocol must be reviewed before engineering. Use one branch/PR per task, no direct pushes to main after initialization, no self-merge, no secrets or private datasets. Public repository: use synthetic data, public sources and redacted artifacts only. No paid infrastructure or live cloud access without owner approval. Do not copy third-party code without a license review.

See repository issues for the director desk, master tracker and active assignment.

## Constitution

See [CONSTITUTION.md](CONSTITUTION.md) for the project's guiding principles, provisional architectural preferences and evidence-driven amendment process.

## Licensing

The first-party core software is proposed under [Business Source License 1.1](LICENSE), with a broad production-use grant and AGPL-3.0-only as its Change License. BUSL-covered versions are source-available, not open source until conversion. Independent future SDKs and clients are intended for Apache-2.0 licensing where explicitly marked; separate commercial licensing may be offered for rights held by the owner. See [licensing policy and future direction](docs/LICENSING.md) for boundaries, release obligations and deferred commercialization. This research project makes no commercial availability or production-readiness claim.
