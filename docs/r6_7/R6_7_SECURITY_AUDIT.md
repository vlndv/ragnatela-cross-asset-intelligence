# Security and publication audit

| Check | Evidence and disposition |
| --- | --- |
| Frozen baseline | Original V7 commit, tree, canonical fingerprint and pending draft verified. R6.6 published exactly at its existing audited commit. Main and the historical research refs stayed outside the change set. |
| Review scope | R6.7 changes only application and synthetic test paths in the executable change. Documentation and sanitized test summaries are a separate change. |
| Ruff | Changed application and new test formatting passed. Changed-path lint found seven findings, all reproduced on the unmodified historical R11 test module. No new lint finding. |
| Bandit | 0 high, 9 medium and 18 low. The 9 medium B608 query-construction findings are present in V7. The added low-severity subprocess import is the read-only Windows Time wrapper. Its executable and argument list are fixed, execution uses no shell flag, and failures block. |
| Dependency advisory cache | 14 matching package versions for each interpreter. The dated 2026-12-07 16:59:16 UTC PyPI snapshot had no active advisories for those versions. Fresh advisory coverage is unverified. |
| Source and test secret scan | Two public Federal Reserve H.15 data identifiers, 20 expected test fingerprints, and one synthetic test credential keyword. No real provider credential was identified. |
| Runtime boundaries | No provider implementation, deadline journal, mandatory process gate or numerical fingerprint changes. The socket-import test allows only the two Windows bind constants in the scoped listener module and continues to disallow a socket import elsewhere. |
| Evidence boundary | No private authorization receipt, operational state database, full process command line, market data payload or raw JUnit/test log is published. Manifest digests identify ignored local evidence. |

The residual assumptions are trusted local filesystem writers, stable file identities, supported Windows status output and cooperative use of the storage and resource interfaces. A kernel lock, scoped database fence and SQLite transaction protect their specified resources. These checks do not claim that an administrator with arbitrary write privileges cannot replace all trusted files.
