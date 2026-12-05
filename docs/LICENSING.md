# Licensing policy and future direction

Status: owner-selected strategy; proposed legal wording subject to owner confirmation and qualified IP/legal review before adoption on main or distribution. No commercial product, paid tier, customer promise, launch date or additional engineering authorization is established here.

## License boundaries

- **Core:** Business Source License 1.1 (BUSL-1.1), as set out in the root LICENSE, including its Additional Use Grant. The work is source-available, not OSI-approved open source while BUSL applies. Coverage requires an explicit file or component designation; the root text alone does not license every repository file.
- **Change License:** AGPL-3.0-only. Each future version distributed under BUSL must have a recorded Change Date no later than its fourth anniversary of first public distribution under BUSL; an earlier Change Date applies if stated. The initial draft uses 2030-12-05. Never reset or extend a prior version's deadline. Track the actual distribution dates and immutable version-specific license texts at release.
- **SDKs and clients:** independent first-party SDKs, client libraries and integration examples intended for broad adoption may be explicitly released under Apache-2.0. No existing core, experiment or client files are relicensed merely by this policy or by including the reference text in LICENSES/. Mark each future Apache-licensed component with its own LICENSE, applicable NOTICE and SPDX headers; review dependency boundaries and avoid incorporating BUSL-covered core into permissively licensed SDKs without appropriate rights.
- **Commercial alternatives:** the owner may grant separate commercial terms for material for which the owner has sufficient licensing rights. Ordinary permitted production use does not require a commercial agreement. A competing managed or embedded infrastructure offering using BUSL-covered versions falls outside the production grant. After a version converts, its AGPL rights apply; neither commercial licensing nor trademark policy can retroactively remove those rights.
- **Other materials:** third-party components, citations, data and documents retain their own applicable terms. Separate licensing of original research and documentation (e.g. CC BY 4.0) can be considered after provenance review; no blanket documentation license is created here.

Canonical license references: https://mariadb.com/bsl11/ ; https://www.gnu.org/licenses/agpl-3.0.html ; https://www.apache.org/licenses/LICENSE-2.0 . The standard license texts in LICENSES/ are references, not an alternative present-day grant for the core.

## Proposed scope inventory

| Path or material | Proposed treatment |
|---|---|
| Future core implementation | BUSL-1.1 only when expressly designated, following rights/dependency review. No production core currently exists on main. |
| `harness/` and associated research experiment files (open PR #8) | Historical research artifact; no new license grant by this PR. Decide and mark software separately if adopted or distributed. Preserve frozen evidence. |
| `pilot/pf1/` (open PR #14) | Candidate BUSL-1.1 component; not yet designated or relicensed. Apply a component-level notice only after rights review and when separately authorized, without modifying the accepted prototype head. |
| Research, governance, protocol and design documents, including open PRs #11/#12, `docs/`, `README.md`, `CONSTITUTION.md` | No blanket new grant. Consider separate documentation/research license after provenance review. |
| Future independent SDKs and examples | Apache-2.0 only where expressly designated. |
| `LICENSES/` and third-party material | Reference texts and existing third-party terms; not covered by the BUSL grant. |

For undesignated first-party material, no additional copyright license is granted by this proposal; statutory rights, prior grants and applicable GitHub terms (including public viewing and forking through GitHub) are unaffected. A public draft PR is visible; draft status is not itself a guarantee that a publicly offered license has no legal effect. The explicit designation requirement avoids treating this proposal as a blanket grant. Before a covered release, include the applicable version-specific license text and record the designated paths, first public distribution date, and Change Date. Use explicit `AGPL-3.0-only` notices on conversion rather than assuming the reference text's illustrative boilerplate selects the version.

## Licensing inquiries

Open a licensing inquiry in the [project issue tracker](https://github.com/purushpsm147/EpistemicDB/issues) with a brief non-confidential description of the proposed use. Do not post private data, credentials, commercial terms or personal contact details. No commercial offer or support commitment is made by this contact route.

## Before accepting outside contributions or distributing releases

Confirm the licensor's legal identity, ownership and employer-IP separation, including provenance of AI-assisted work, the scope of copyrightable contributions, and applicable tool and dependency terms. Audit existing first-party material and third-party rights before applying the license to it, including the open research and prototype PRs. No assertion of exclusive copyright over AI-generated output or independently developed ideas. Obtain a legally reviewed contributor agreement granting sufficient copyright and patent permissions for the chosen licensing model and alternative commercial licensing; do not accept external contributions into the dual-licensed core before this is settled. A DCO alone is not a relicensing grant. Document dependencies, notices, contribution provenance and release-specific license dates. Obtain owner ratification of the exact Additional Use Grant and legal review of AGPLv3 compatibility with BUSL's Change License covenant, including GPLv3 section 13. The draft uses the existing GitHub owner handle rather than asserting a company or unconfirmed legal identity.

## Future commercialization (side note, not an active milestone)

Our present goal remains a useful, reliable LLM-native knowledge system, not revenue. Preserve the existing PF0–PF4 gates and just-in-time AWS access instruction. Before commercialization consider:

1. Real-LLM utility evidence versus strong equivalent-information baselines; honest negative results and simplify/pivot decisions.
2. LLM-friendly provenance and context contracts, traceable evidence and uncertainty, authorization, freshness, safe expansion and robust semantics.
3. A usable persistent local MVP and practical integration APIs, stability, correctness, recovery, observability and security.
4. Demonstrable advantage or useful equivalence against established databases and alternative architectures under representative workloads, with measured cost, latency, coverage and reliability. No claim of superiority without evidence.
5. Developer usability, documentation, SDKs and genuine adoption; independent evaluation and enterprise design partners.
6. Only if warranted, revisit commercial support, OEM licenses, customer-hosted enterprise offerings and AWS/Azure/GCP Marketplace distribution, preferably customer-hosted first. Validate licensing, procurement, seller eligibility, taxes, security and support obligations at that time.

No deadlines, commercial architecture, paid infrastructure, marketplace listing, pricing, or new product work is authorized. Scientific and engineering priorities remain unchanged.
