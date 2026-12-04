# RAGNATELA R2 Final Validation

## Engineering results

- Standalone Python 3.11.16: **222 passed** in 36.18 seconds.
- Standalone Python 3.14.9: **222 passed** in 38.03 seconds.
- Optional storage/dashboard focused suite: **26 passed** with PyArrow 23.0.1 and DuckDB 1.5.6 on both Python versions.
- Protected source RAGNATELA suite: **188 passed** on Python 3.11 in 47.27 seconds and Python 3.14 in 48.42 seconds.
- PLEROMA-XAU full regression: **3,134 passed** on Python 3.11 in 150.17 seconds and **3,134 passed** on Python 3.14 in 161.10 seconds.
- The collector startup/stop race repair passed its focused test 10/10 on each Python version; the changed module passes Ruff lint.
- Full-tree Ruff was executed and reports six pre-existing frozen-boundary lint findings and 49 pre-existing formatting deltas. These were not mass-rewritten because that would alter the certified extraction solely for style. This is recorded style debt, not a hidden pass.
- R3–R10 representative numerical fingerprints: exact pass through the unchanged R12 assertions.

Final licensed wheel `ragnatela_cross_asset_intelligence-1.1.0-py3-none-any.whl`:

- SHA-256 `d0ea73f9d67d741cb192cc410a7f07e59d5595f4a3981a38c060676bb540e89e`.
- 99,200 bytes.
- Metadata 2.4 carries `License-Expression: Apache-2.0` and `License-File: LICENSE`.
- The packaged license SHA-256 is `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`.
- Installed imports and health `OK` passed on Python 3.11 and 3.14.

Final licensed sdist `ragnatela_cross_asset_intelligence-1.1.0.tar.gz`:

- SHA-256 `d5e83074f812120769404ad5d801bea8ca6b04f2827b4dc02ab440b0c8e5dc8c`.
- 127,824 bytes.
- Root `LICENSE` is present with the same authoritative hash.

Twine checks passed both licensed distributions. Build outputs remain outside the
repository and no artifact was published to a registry.

## Windows operations

An actual hidden collector process was started from the source candidate, observed `RUNNING`, stopped through `ragnatela observatory-stop`, observed `STOPPED`, and released its process lease. No Task Scheduler entry was installed. The tested empty-provider idle snapshot used approximately 29 MB working-set memory, 0.25 process CPU seconds during startup/one cycle, a 4 KiB initial SQLite main file, zero backlog, zero pending outcomes and zero failed runs. These figures are a bounded smoke measurement, not capacity guarantees.

## Rights and publication

The owner declaration was electronically executed in the authenticated project
conversation on 2026-12-01. It identifies England and Wales, United Kingdom as the
jurisdiction, discloses Codex development assistance, authorizes Apache-2.0 for
original material the owner may lawfully license, and supplies a knowledge-qualified
patent statement. Repository provenance and third-party audits qualify the reviewed
source scope without turning owner representations into independently proven facts.

The complete verified Apache-2.0 text, SPDX metadata, scope notice, dependency
license record and Federal Reserve attribution are present in the licensed
candidate. The only remaining publication gate is explicit owner approval of the
new manifest and Git tree produced by these necessary release-layer changes.

Private Phase 7B-10/7B-11/R2 evidence and eight extraction/provenance files are absent from the public candidate index. No public commit or push was made.

## Required final answers

1. **Ownership declaration completed:** yes; received with electronic signature text, execution date and jurisdiction through the authenticated owner conversation.
2. **Unresolved rights:** no material third-party rights issue is identified for the reviewed scope. Relationship/assignment/patent-knowledge facts remain owner representations. Exact approval of the changed licensed tree remains pending.
3. **Apache-2.0 authorized:** yes for original material the declarant has authority to license; application to the final changed tree awaits its exact approval.
4. **Files approved for release:** all final-manifest files are rights-qualified for owner review; publication approval remains pending for the new exact hashes. Board facts retain separate attribution.
5. **GitHub published:** no.
6. **Remote SHA:** none.
7. **Collector independent of terminal:** yes, implemented and tested.
8. **Windows restart behavior:** durable cursor/dedup/lease/backup recovery and real start/stop pass; OS reboot/Task Scheduler startup not activated or tested.
9. **Connected providers:** none live; only deterministic offline/provider interfaces.
10. **Qualified assets:** historical H.10 USD broad proxy and H.15 US02Y/US10Y/US10Y real facts; local XAU/XAG boundary unconfigured; other requested markets unavailable.
11. **Persisted observations:** instrument/source/timestamps/availability/basis/value/OHLCV/bid/ask/unit/currency/market/freshness/quality/run identity plus cursors/gaps.
12. **Graph versioning:** append-only edges with valid and recorded times and calculation-record references.
13. **Forward outcomes:** frozen event inputs, predefined horizons, pending until mature, deterministic resolver, explicit missing status.
14. **Terminal dashboard:** implemented with eight screens and tested Textual keyboard navigation.
15. **Historical playback:** operational and tested with availability cutoffs.
16. **Research RAG:** deterministic database/FTS query and calculations operational; model/vector RAG only specified and not enabled.
17. **Data limitations:** no live feeds, incomplete asset universe/calendars, unavoidable host/network gaps and descriptive-only statistics.
18. **Resources:** smoke result approximately 29 MB working set, 0.25 CPU seconds at startup/cycle, 4 KiB initial SQLite main file; growth depends on data frequency and retention.
19. **R3–R10 fingerprints:** unchanged, exact pass.
20. **Protected systems:** original Pleroma and PLEROMA-XAU production refs unchanged; V4 suspended, C04 inactive, Tier A/GABRIEL preserved; no broker or paid inference activity.

Scientific classification remains `RAGNATELA_RESEARCH_ONLY` and `NO_DEFENSIBLE_CANDIDATE`.
