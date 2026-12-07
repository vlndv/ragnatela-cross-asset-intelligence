# R6.4 Security Audit

## Results

| Control | Result |
|---|---|
| Strict allow-listed GET surface | PASS |
| Account/order/trade/position path rejection | PASS |
| Redirect rejection | Preserved |
| TLS certificate and hostname validation | PASS |
| Untrusted certificate rejection | PASS |
| Authorization excluded from repr and ledger | PASS |
| Header length/control-character sanitation | Preserved |
| No credential in local certificate fixture | PASS; generated temporary test key only |
| Bandit high-severity scan of `src` | PASS; no finding |
| Dependency audit | PASS; no known dependency vulnerability |
| Changed-file secret scan | PASS after false-positive review |
| Package inspection/import | PASS |

`detect-secrets` reported two high-entropy strings in `live_providers.py`. They are the pre-existing public Federal Reserve H.10/H.15 DDP package identifiers, not secrets, and were present at the R6.3 baseline.

The dependency auditor skipped the local project distribution because it is not a PyPI dependency; this is recorded, not presented as an audited third-party package. There were no new runtime dependencies.

The test suite uses a literal `fixture-only-secret` solely to assert that credentials do not appear in diagnostics. No Windows Credential Manager access occurred. No live credential was read.
