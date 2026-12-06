# FOUND-01 — Source-verification map

Access date: 2026-12-04. Network: the existing personal "EpistemicDB" environment (arXiv, Crossref, DBLP, VLDB).

**Read levels.**
- **[FT]**: the cited location was read in full text of the stated version. No source was read cover to cover.
- **[ABS]**: abstract only.
- **[META]**: bibliographic metadata only (Crossref).
- **[Q]**: quarantined per Order 007, not relied on.

| Claim in FOUND-01 | Source | Verified metadata | Read level, location |
|---|---|---|---|
| Relational model as state basis | Codd, "A Relational Model of Data for Large Shared Data Banks" | CACM 13(6):377–387, 1970, doi:10.1145/362384.362685 | [META] |
| Semiring provenance for positive queries | Green, Karvounarakis, Tannen, "Provenance Semirings" | PODS 2007, pp. 31–40, doi:10.1145/1265530.1265535 | [META] (via Grädel & Tannen [FT] statements) |
| Provenance originally for positive languages; negation causes problems; dual indeterminates; finite universe essential | Grädel & Tannen, "Semiring Provenance for First-Order Model Checking" | arXiv:1712.01980v1 (2017) | **[FT]** §1 p. 1; §2 p. 4 ("finiteness of the universe A … essential"); §3 p. 8 ("difference/negation cause problems"; dual indeterminates) |
| Phantoms (P3/A3), read skew (A5A), snapshot isolation | Berenson, Bernstein, Gray, Melton, O'Neil, O'Neil, "A Critique of ANSI SQL Isolation Levels" | SIGMOD Record 24(2):1–10, 1995, doi:10.1145/568271.223785; arXiv:cs/0701157 | **[FT]** §2.2 (P3 phantom), §3 (A3), §4 (A5A Read Skew; snapshot isolation precludes A5A) |
| Information bottleneck objective; requires the joint p(x, y); data-processing bound | Tishby, Pereira, Bialek, "The Information Bottleneck Method" | arXiv:physics/0004057v1 (2000) | **[FT]** §3 p. 8 (assumes p(x, y)); §3.1 p. 9, Eqs. (14)–(15) |
| Rate–distortion background | Cover & Thomas, *Elements of Information Theory* | Wiley, doi:10.1002/0471200611 | [META] (cited as Ref. [2] by Tishby et al.) |
| Calibration definition; modern networks miscalibrated | Guo, Pleiss, Sun, Weinberger, "On Calibration of Modern Neural Networks" | ICML 2017, PMLR 70; arXiv:1706.04599 | **[FT]** §2, Eq. (1) (perfect calibration) |
| LMs well-calibrated on formatted MC/TF; P(True); RLHF miscalibration remediable by temperature | Kadavath et al., "Language Models (Mostly) Know What They Know" | arXiv:2207.05221 | [ABS] + table of contents §3.2–3.3 |
| Verbalized confidence better-calibrated than token probabilities for RLHF models | Tian et al., "Just Ask for Calibration" | arXiv:2305.14975v2 (arXiv comment: "EMNLP 2023 Camera Ready") | [ABS] |
| Long-context position sensitivity (motivates the compiler and budget) | Liu et al., "Lost in the Middle" | TACL 12:157–173, 2024, doi:10.1162/tacl_a_00638; arXiv:2307.03172 | [ABS] |
| RAG baseline | Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" | arXiv:2005.11401v4 (arXiv comment: "Accepted at NeurIPS 2020") | [ABS] |
| Probabilistic databases (upgrade path, hardness) | Dalvi & Suciu, "Efficient Query Evaluation on Probabilistic Databases"; Suciu, Olteanu, Ré, Koch, *Probabilistic Databases* | VLDB 2004, pp. 864–875; Synthesis Lectures 2011, doi:10.1007/978-3-031-01879-4 | [META] (VLDB PDF returned 403) |
| Possible-worlds representation | Abiteboul, Kanellakis, Grahne | SIGMOD Record 16(3):34–48, 1987, doi:10.1145/38714.38724 | [META] |
| Closed-world assumption | Reiter, "On Closed World Data Bases" | *Logic and Data Bases*, 1978, pp. 55–76 | [META] |
| Value of information | Howard, "Information Value Theory" | IEEE TSSC 2(1):22–26, 1966, doi:10.1109/tssc.1966.300074 | [META] |
| Temporal data management (as-of semantics) | Jensen & Snodgrass | IEEE TKDE 11(1):36–44, 1999, doi:10.1109/69.755613 | [META] |
| IVM, irrelevant updates, predicate locks, CQN, prompt-cache pricing, re-reading economics | RES-01 `PRIOR_ART.md` §4, §6.2 | as verified there | as labelled there |
| Expiry, range-version counters, fence, `current`-only API abstention | E001a protocol §3.5, §4.1, §4.3, §4.3a | frozen protocol | [FT] (repository) |
| Partial-database / completeness framing | Razniewski & Nutt PVLDB 2011 | doi:10.14778/3402707.3402715 | framing only; **theorem/complexity details [Q]** |
| PostgreSQL row-level security; Zelkova; Levy 1996; Doyle; first-order undecidability | R01 | — | **[Q]**: not relied on |

**Machine checks** (`proofs/`, run 2026-12-04 with `z3-solver` 5.4.2 Python bindings; 25/25 PASS in total):
- `reuse_soundness.smt2` → unsat (Theorem 1 core step).
- `check_core.py` (16/16) → C1 sat, T1 unsat, C3 sat, C5 sat, C2 sat, C2′ unsat; exact arithmetic for WE1/WE3 and the Bayes examples.
- `check_extensions.py` (9/9; Part II) → X1 sat, X2 unsat, X3 unsat, X4 sat, X5 unsat, X5′ sat, X6 unsat, X7 sat, X7′ unsat.

- `check_gemini.py` (16/16; external-review verification) → G1 unsat, G1′ sat, G2 sat, G3 unsat, G3′ sat, G4 sat, G5 sat, G6 unsat, G7 unsat, G7′ sat; exact arithmetic of the external worked examples. Total across files: 41/41.
- External-review part 2: DBSP, Budiu et al., arXiv:2203.16684v1 [ABS] (efficient IVM incl. non-monotonic recursion); Geerts & Poggi, J. Applied Logic 8(2):173–185, 2010, doi:10.1016/j.jal.2009.09.001 [META]; Amsterdamer, Deutch, Tannen, PODS 2011, pp. 153–164, doi:10.1145/1989284.1989302 [META]; Dalvi & Suciu, VLDB J. 16(4):523–544, doi:10.1007/s00778-006-0004-3 [META].
- Write skew (A5B) under snapshot isolation: Berenson et al. **[FT]** §4.2 ("Write Skew (A5B) obviously can occur in a Snapshot Isolation history"), Remark 9, Table 4 (p. 9).
- Non-determinism of "deterministic" LLM settings: Atil et al., arXiv:2408.04667v5 [ABS].
- E001 R10 figures and Order 003-R11 wording: PR #8 (repository record).

**Part II citations** reuse rows above: E001a §3.5 (token rule), §4.3a, §5.3; Berenson et al. §4 (read skew); RES-01 [META] for irrelevant updates (Blakeley et al.; Elkan; Levy & Sagiv) and early cutoff (Mokhov et al.). No new external source was added in Part II.

**PF0 pass (Orders 008/009, 2026-12-05).**
- No new literature was read, and no SMT checks were added (Order 009). Proof files are unchanged.
- The PostgreSQL transaction-isolation documentation (repeatable-read snapshot vs serializable anomaly prevention with retries) was checked by the Director in the Order 008 review, not by RES-02. It is cited as director-verified.
- PF1 route prices come from Anthropic's model table as cached in the Claude API skill on 2026-11-03: claude-opus-5-5 $4/$20, claude-haiku-5-5 $0.10/$0.50 per MTok. They must be re-verified at approval. They are planning inputs, not evidence.
- **Superseded (Order 010):** the PF1 plan no longer proposes prices or a paid route. The route section relies on ENG-01's route note (#13 comment 7440685978) and the owner's AWS addendum (#1 comment 7442105279).
