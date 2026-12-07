# R6.3 Security Audit

## Scope and result

R6.3 adds diagnostic metadata, a read-only audit tool, fixture tests and documentation. No provider key, live Twelve Data payload, R6.2 database, authorization receipt, WAL, lease or raw response was added to Git.

- Transport remains HTTPS GET-only with an exact path allow-list.
- Authorization headers are used only in memory and excluded from details/ledger.
- Captured response headers are limited to bounded printable `RequestID`, `X-Request-ID` and `Retry-After` values.
- Sanitized path and granularity contain no query credential.
- The audit tool enforces SQLite URI `mode=ro` and `PRAGMA query_only=ON`.
- No account, order, trade or position route was added.
- No new listener, service, Task Scheduler task, broker mutation or paid access was created.
- Twelve Data code/credential configuration was deliberately not added because entitlement failed.

## Validation

- Bandit high-severity scan: PASS, zero high findings.
- `pip-audit`: PASS, no known dependency vulnerabilities; the local RAGNATELA package is correctly reported as not present on PyPI.
- detect-secrets 1.5.0: two findings, both reviewed false positives: the pre-existing public Federal Reserve H.10/H.15 DDP package identifiers in `live_providers.py`. No new credential finding.
- Ruff, compileall, wheel, sdist, Twine checks and isolated installed-wheel import: PASS.
- Full Python 3.11 and 3.14 regressions: PASS.

Public release remains a separate owner decision; Twelve Data raw market data must not be committed or redistributed.
