# R6.5 Deterministic Fault Matrix

| Requirement | Offline evidence | Result |
|---|---|---|
| 1 Per-request baseline | R6.4 A/B fixture and R6.5 generation test | PASS |
| 2 Persistent reuse | real localhost TLS, 2/10 GETs on one connection | PASS |
| 3 Alternating schedule | 60-arm exact schedule test | PASS |
| 4 Equal parameters | `BudgetedABTransport` rejects any mismatch | PASS |
| 5 Request ceiling | 480 admitted; 481st rejected before delegate | PASS |
| 6 Timeout | slow-header/body R6.4 tests | PASS |
| 7–12 HTTP 200/429/500/502/503/504 | framed-status parameter matrix | PASS |
| 13 Four attempts | R6.3 exhaustion test | PASS |
| 14–15 Circuit open/recovery | five-exhaustion/reset tests | PASS |
| 16 Idle close | failed attempt then authorized recreation | PASS |
| 17 TCP reset | invalidation, no hidden GET | PASS |
| 18 TLS failure | untrusted certificate rejected | PASS |
| 19 Partial response | incomplete length invalidates | PASS |
| 20 RequestID | sanitized response-header test | PASS |
| 21 Generation | A increments each GET; B stable on reuse | PASS |
| 22 No hidden retries | one delegate call per wrapper authorization | PASS |
| 23–24 Gap creation/recovery | R6.3 reliability tests | PASS |
| 25 Deduplication | recovery and complete suites | PASS |
| 26 Cursor persistence | injected persistence failure test | PASS |
| 27 SQLite fencing | R6.2 generation suite | PASS |
| 28 Graceful stop | service and transport shutdown tests | PASS |
| 29 Crash reconciliation | contiguous block/deadline/budget validation | PASS |
| 30 Immutable deadline | aware-time exact deadline test | PASS |
| 31 Fresh roots | absent/empty/distinct validation | PASS |
| 32 Owner authorization | exact receipt validation | PASS |
| 33 Missing credential | injected `None` rejected, no lookup | PASS |
| 34 Secret redaction | repr/ledger/draft/scan tests | PASS |
| 35 Invalid protocol | V1 constants immutable | PASS |
| 36 Invalid candidate | malformed/mismatched SHA rejected | PASS |

Focused R6.5, R6.4, R6.3 and lease coverage passed 78 tests with the established one intentional real-time skip. All provider behavior is synthetic or localhost-only.
