# R6.4 Comprehensive Report

## Scope and preservation

R6.4 started from the exact published R6.3 commit `68c70cf14de5be628c3935e60c71de0c138f2776` on `research/r6-4-oanda-persistent-https`. The preflight found two unrelated untracked owner files under `docs/r6/`; they were neither read as inputs, edited, staged nor committed.

At 2026-12-07T11:47:30Z the protected R6.2 process, PID 18344, was still active and its immutable deadline (2026-12-07T14:17:59.222217Z) had not occurred. R6.4 therefore made no claim about R6.2 completion and did not open its live SQLite database. The database, WAL, SHM, lease, authorization, logs and private evidence were not mutated by R6.4.

## Implementation

`HttpsConnectionPolicy` defines exactly `PER_REQUEST` and `PERSISTENT_EXPERIMENTAL`. The provider constructor defaults to the former and rejects an unknown value. The new transport uses one `HTTPSConnection`, one lock and the explicit states `NEW`, `CONNECTING`, `READY`, `IN_REQUEST`, `RECREATE_REQUIRED`, and `CLOSED`.

A successful fully framed response can be reused unless the response or server asks to close. A fully consumed 429/500/502/503/504 remains a failed application request but does not automatically poison a protocol-safe connection. A timeout, DNS/refusal error, TLS error, reset, broken pipe, EOF, malformed status, incomplete body, invalid framing or unread oversized body invalidates it. No invalidation causes an automatic GET replay.

The collector's original retry loop remains the only application retry authority: attempts 0–3, delays 1/2/4 seconds, circuit failure unit equal to one exhausted collection, threshold five, reset 300 seconds. Connection generation is independent of request attempt number.

## Official protocol context

OANDA's [best-practices documentation](https://developer.oanda.com/rest-live-v20/best-practices/) recommends limiting new connections and explains that HTTP/1.1 persistence allows multiple requests on an established connection. Its [instrument definitions](https://developer.oanda.com/rest-live-v20/instrument-df/) define M5, bid/ask/mid candle data, volume, time and `complete`. R6.4 preserves the existing OANDA request and parsing code for those fields.

Those documents justify testing persistence; they do not identify the component that emitted the R6.2 504 responses and do not establish that persistence will eliminate them.

## Evidence results

- Local HTTPS reuse: 2 and 10 sequential GETs traversed one accepted TCP/TLS connection.
- Cross-instrument reuse: XAUUSD and XAGUSD fixture requests used the same host-bound connection while retaining distinct source instruments.
- A/B: 10 GETs/10 successful responses/150 bytes for each mode; 10 connections in `PER_REQUEST`, 1 in `PERSISTENT_EXPERIMENTAL`; semantic equivalence true.
- HTTP statuses: 429, 500, 502, 503 and 504 were visible failures; a safely framed connection remained reusable.
- Broken state: partial bodies and connection-level errors invalidated the socket and incremented generation only when a later request established a replacement.
- Concurrency: two simultaneous callers were serialized; close during a request waited for that bounded operation and then prevented later requests.
- TLS: hostname verification and `CERT_REQUIRED` were asserted; an untrusted local certificate failed.
- Diagnostics: request chain, attempt, sanitized path, instrument, granularity, generation, reuse, recreation, duration, status, RequestID, Retry-After and server close are captured where available. Authorization is never recorded.

## Validation

Python 3.11.16 and Python 3.14.9 each passed 328 tests with the established single intentional real-time skip. Numerical certification passed 74/74 on each. The focused transport file expands to 30 passing cases; the focused transport/retry/fencing/Market Memory group passed 90 with the same intentional skip.

Ruff lint and format pass on all candidate paths. `compileall`, wheel/sdist build, Twine checks and isolated installed-wheel import pass. Bandit reported no high-severity finding. `pip-audit` found no known dependency vulnerability and explicitly skipped the local non-PyPI project distribution. Changed-file secret scanning found only the two pre-existing public Federal Reserve package identifiers.

## Classification

All final acceptance gates are satisfied for offline engineering. Readiness is limited to owner review of a future protocol; it is not activation approval.

`R6_4_PERSISTENT_HTTPS_ENGINEERING_PASS`

`R6_4_READY_FOR_OWNER_LIVE_QUALIFICATION_REVIEW`
