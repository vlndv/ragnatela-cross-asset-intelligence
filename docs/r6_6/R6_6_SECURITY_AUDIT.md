# Security validation and residual issues

| Check | Result |
| --- | --- |
| Frozen ownership/security review | Replacement gate not qualified. Stale bootstrap mutation, already-open maintenance writes, malformed ownership accepted by acquisition and generation rollback are reproducible. |
| Ruff on new review fixture | Lint and format passed. |
| Ruff on frozen source and tests | 187 existing lint findings. 55 existing files would be reformatted. No cleanup in this branch. |
| Bandit on frozen source | 0 high, 9 medium, 17 low. The 9 medium findings are B608 query construction review items. These belong to the frozen baseline. A clean static result was not obtained. |
| Cached dependency advisory review | 14 matching package/version records per environment, 0 active advisories in the cache dated 2026-12-07 16:59:16 UTC. Fresh advisory coverage was not established. |
| Frozen executable-tree secret scan | Two public Federal Reserve H.15 data identifiers, 20 test high-entropy fixtures, one synthetic test-token keyword and 255 documentation hash records. |
| Published V7 documentation and review scan | Scanned separately because the published V7 documentation is a child commit. V7 produced 64 hexadecimal identity and evidence matches across the draft, manifest and observed-case report. The R6.6 scan produced 52 hexadecimal matches, all in its evidence manifest. The published Git manifest and pending draft were verified separately. |
| Package validation | Offline wheel/sdist and strict Twine passed, isolated install imports and harmless help checks passed. |
| Live credentials, OANDA calls, protected system changes | None during R6.6. |

SQLite failure and Windows discovery evidence remain fail-closed in the frozen runner. Process enumeration cannot guarantee exclusive resources on its own. A future policy should retain early positive same-root evidence, treat only unrelated unknown metadata as diagnostic after authoritative validation, and prove equivalent protection for each affected entry point. [Invariant review](THREAT_MODEL_AND_SECURITY_INVARIANTS.md)
