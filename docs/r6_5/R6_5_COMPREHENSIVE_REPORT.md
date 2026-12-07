# R6.5 Comprehensive Report

## Baseline and isolation

R6.5 was branched from the exact R6.4 publication head `9a027d0df83d402a1ddd64cb5f4d6db1e1303273`. The R6.4 transport candidate `00f62c9ce39752210e3697eebc78527ffc8300b8` and tree `dc9f9949d549721ad007a449e989b54f470354b5` remain ancestors and unchanged. Persistent mode remains disabled by default.

Two unrelated untracked owner reports under `docs/r6/` were preserved and excluded. No R6.1–R6.4 tracked evidence, external R6.2 artifact or protected project was modified.

## Prepared implementation

`r6_5_live_ab.py` defines an immutable candidate-bound protocol, balanced schedule, fail-before-send request budget, exact request wrapper, authorization validator, fresh-root checks, immutable deadline, checkpoint reconciliation, clock and credential preflight validators, sanitized evidence model and metrics analysis. `r6_5_protocol.py` exposes fingerprint, schedule and offline receipt-validation commands only.

`CollectorService` now exposes the authoritative attempt number to an optional provider hook without changing its retry loop. The OANDA provider forwards that hook to the R6.5 budget wrapper. This lets the guard count every actual GET against the correct attempt before delegation.

Connection diagnostics now give both arms monotonic generation numbers. Persistent records additionally capture connection state, age, idle duration and requests before/after the request. Credentials and raw responses remain excluded.

## Experiment mechanics

The 30 blocks are scheduled at offsets 0 through 1,740 seconds. Each block runs two arms sequentially; no concurrent request or shared active state database is permitted. If a block overruns, no catch-up overlap occurs. The immutable 1,800-second deadline, ownership health and 480-GET ceiling take priority over completing the schedule.

Separate fresh state and private-evidence roots are required for the two-arm experiment. The future coordinator uses one process and serialized arm execution. Each arm retains independent transport, cursor, connection and reliability evidence while using the same provider, endpoints and candle parameters.

## Scientific interpretation

Primary metrics are connections per successful GET, collection-cycle success, HTTP 504 per HTTP attempt and exhausted collection cycles. Secondary metrics include P50/P95/P99 request latency, establishment/reconnection timing, stale-socket incidence, gap/recovery, duplicates, cursor integrity and resources.

Raw counts and Wilson 95% intervals are reported for proportions where meaningful. Requests inside a single provider incident are clustered and must not be treated as independent. No 504 events yields `NOT_ESTABLISHED_NO_HTTP_504_EVENTS`; observed events in this short run remain insufficient for a causal reliability claim.

## Validation and security

The authoritative full suites passed 362+1 on Python 3.11 and 3.14. Numerical tests passed 74/74 on both. The focused set passed 78+1. Candidate-path lint/format, compileall, packages, Twine, installed import, Bandit, dependency audit and reviewed secret scan passed.

The public draft remains `PENDING_OWNER_DECISION` with null approval. It stores credential source identity, never token material. A future `AUTHORIZED` receipt must match candidate, tree, protocol fingerprint, run/root identities, instruments, policies, budget, duration, stop/recovery rules, USD 0 and no-trading authority.

## Outcome

R6.5 engineering preparation passes. Live qualification is neither authorized nor executed, and no claim of remediated 504 behavior is made.
