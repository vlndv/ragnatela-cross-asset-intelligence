# R6.4 Executive Report

Task identity: `RAGNATELA_R6_4_PERSISTENT_HTTPS_ENGINEERING_V1`

Engineering candidate: `00f62c9ce39752210e3697eebc78527ffc8300b8`

Candidate tree: `dc9f9949d549721ad007a449e989b54f470354b5`

Baseline: `68c70cf14de5be628c3935e60c71de0c138f2776`

## Decision

`R6_4_PERSISTENT_HTTPS_ENGINEERING_PASS`

`R6_4_READY_FOR_OWNER_LIVE_QUALIFICATION_REVIEW`

The selected implementation is a separate `PersistentReadOnlyHttpsTransport` behind the explicit `PERSISTENT_EXPERIMENTAL` policy. `PER_REQUEST` remains the default; an absent or invalid policy cannot enable persistence. The transport owns at most one connection, serializes requests with one lock, fully consumes and validates response framing, and recreates only when a later caller makes another collector-authorized attempt. It never repeats a GET internally.

The reproducible localhost A/B comparison returned identical response sequences and identical GET counts. Per-request mode accepted 10 TCP/TLS connections for 10 requests; persistent mode accepted 1. This is connection-reuse evidence only. It is not evidence of lower live OANDA 504 incidence.

## Qualification summary

| Gate | Result | Direct evidence |
|---|---|---|
| Real HTTPS reuse | PASS | `test_real_https_requests_reuse_exactly_one_tls_connection`; 2 and 10 requests, one accepted connection |
| Recreation and stale framing | PASS | close, idle-close, truncation, reset, refusal, malformed response and timeout tests |
| Serialized access | PASS | two concurrent callers; server maximum active request count 1 |
| TLS and hostname verification | PASS | isolated CA trust; untrusted self-signed certificate rejected |
| GET-only allow-list | PASS | account/order path rejected before any connection |
| Frozen retry/circuit policy | PASS | unchanged service loop plus R6.3 504 tests |
| 504 transparency | PASS | 429/500/502/503/504 retained as failed request-ledger entries |
| Credentials and diagnostics | PASS | changed-file secret scan; authorization excluded from repr/ledger |
| Data, cursor, fencing, memory, graph | PASS | focused 90-test preservation set and both full suites |
| Numerical fingerprints | PASS | 74/74 on Python 3.11 and 3.14 |
| Full regression | PASS | 328 passed, one established intentional real-time skip on each version |
| Package/security | PASS | wheel/sdist, Twine, installed wheel, Bandit and dependency audit |
| R6.2 preservation | PASS | no R6.2 path changed or opened writable; active process left untouched |
| Live/provider/paid/production activity | PASS | zero R6.4 provider requests, USD 0, no activation |

The repository-wide Ruff inventory still contains pre-existing style debt outside the candidate. All four candidate Python paths pass Ruff lint and formatting; no legacy file was reformatted merely to make R6.4 appear clean.

## Immutable limitations

- No live OANDA request was sent.
- Synthetic success does not establish any change in live 504 rate.
- A stale idle socket may consume one collector attempt before it is detected; the transport does not hide that failure by replaying the GET.
- The standard-library ten-second socket timeout remains a per-operation timeout, not a proven wall-clock deadline.
- Persistent mode is not wired to an environment variable, CLI, frozen R6.2 protocol or production deployment.

`LIVE_OANDA_QUALIFICATION_NOT_AUTHORIZED`

`LIVE_OANDA_QUALIFICATION_NOT_EXECUTED`

`NEW_24H_ENDURANCE_NOT_AUTHORIZED`

`PERSISTENT_TRANSPORT_NOT_PRODUCTION_ACTIVATED`
