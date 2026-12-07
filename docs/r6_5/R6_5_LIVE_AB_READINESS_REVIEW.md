# R6.5 Live A/B Readiness Review

Classification: **`R6_5_READY_FOR_LIVE_OWNER_AUTHORIZATION`**

Live status remains **`R6_5_LIVE_AB_NOT_AUTHORIZED`** and **`R6_5_LIVE_AB_NOT_EXECUTED`**. Persistent HTTPS remains disabled by default and is not production activated.

## Immutable identity verification

| Identity | Expected | Verified result |
|---|---|---|
| Executable candidate | `e24abbbc3474a29f199da34a106e072afb9a6c15` | exact Git commit exists |
| Candidate tree | `d39e48529bde10d46181f72c8cb2646598196b5a` | exact tree of candidate |
| Frozen protocol | `RAGNATELA_R6_5_LIVE_TRANSPORT_AB_V1` | exact |
| Protocol fingerprint | `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f` | recomputed exact |
| Preparation publication HEAD | `66ba5df5fb7013ec8a66e828feb2050892c1401c` | local and remote exact |
| Documentation HEAD tree | `1c7cd00cfdb8b0674067bd64ec053327853ebcdd` | exact; not substituted for executable candidate |
| Frozen manifest | 24 recorded hashes | 24/24 exact |

The executable candidate differs from the documentation-only preparation HEAD exactly as intended. No candidate source or frozen protocol/report was modified by this review.

## Frozen comparison

- Maximum duration: 1,800 seconds.
- Thirty sequential one-minute blocks.
- Odd blocks: `PER_REQUEST` then `PERSISTENT_EXPERIMENTAL`.
- Even blocks: `PERSISTENT_EXPERIMENTAL` then `PER_REQUEST`.
- Exact routes: `/v3/instruments/XAU_USD/candles` and `/v3/instruments/XAG_USD/candles`.
- Exact query: `count=48`, `granularity=M5`, `price=MBA`, `smooth=false`; completed candles only.
- Scheduled no-retry requests: 120 GETs.
- Absolute transmitted-GET ceiling: 480; delegation refuses the 481st before transmission.
- Application attempts: initial plus three retries; delays 1, 2 and 4 seconds.
- Circuit: five exhausted collection cycles; reset 300 seconds.
- No hidden transport replay, catch-up overlap, additional provider or production state.

## Offline preflight matrix

| Requirement | Result | Evidence/interpretation |
|---|---|---|
| Candidate/tree/protocol fingerprint | PASS | Git objects and offline fingerprint tool |
| Exact transport selection | PASS | frozen A/B schedule payload |
| Persistent default disabled | PASS | provider default `PER_REQUEST`; invalid policy fails closed |
| Endpoint restriction | PASS | exact allow-list; non-GET/account/order/trade/position routes rejected |
| TLS verification | PASS | local HTTPS verification tests; untrusted certificate rejected |
| Request budget | PASS | 480 admitted; 481st refused before delegation |
| Sequential crossover | PASS | exact 60-arm deterministic schedule |
| Attempt accounting | PASS | every HTTP 504 and stale-socket attempt remains in denominators |
| Safe recreation/no hidden replay | PASS | one delegate call per authorized attempt; recreation does not add GET |
| Timeout/completion validation | PASS | slow headers/body, partial body and framing fixtures |
| Retry/circuit preservation | PASS | exact four attempts, 1/2/4 delays, five-cycle open and 300-second reset |
| SQLite fencing | PASS | stale generations rejected; clean STOPPED before release |
| Deduplication/cursor integrity | PASS | no duplicate persistence; cursor does not advance on failed persistence |
| Market Memory/graph | PASS | full and numerical regressions unchanged |
| Emergency stop/graceful termination | PASS | deterministic shutdown and deadline tests |
| Fresh roots | PASS now | both proposed roots absent; identities recompute exactly |
| Owner receipt validation | PASS as a fail-closed control | current draft cannot authorize because decision is PENDING and timestamp null |
| Clock synchronization | PASS at review | W32Time running; final samples -0.211475, -0.211444 and -0.211787 seconds |
| No conflicting collector | PASS at review | R6.2 exited; zero matching active RAGNATELA processes |
| Credential validation | DEFERRED BY POLICY | no credential lookup before a separate authorization |

## Regression evidence

| Validation | Review result |
|---|---|
| Python 3.11 full suite | 362 passed, 1 established intentional skip |
| Python 3.14 full suite | 362 passed, 1 established intentional skip |
| Focused R6.5/R6.4/R6.3/fencing, Python 3.11 | 78 passed, 1 intentional skip |
| Focused R6.5/R6.4/R6.3/fencing, Python 3.14 | 78 passed, 1 intentional skip |
| Numerical Python 3.11 | 74/74 |
| Numerical Python 3.14 | 74/74 |
| Frozen package content hashes | 24/24 exact |

All tests used synthetic data or localhost HTTPS. No OANDA request, credential retrieval, paid service, production activation or new endurance run occurred.

## Owner draft verification

`R6_5_OWNER_AUTHORIZATION_DRAFT.json` remains byte-for-byte unchanged with SHA-256 `37f3a71d63ad41ff492e6213d1c041b83ee4eb169a728e0388c57fa873d35cb0`:

- schema `RAGNATELA_R6_5_OWNER_AUTHORIZATION_V1`;
- run `R6-5-LIVE-AB-PROPOSED-001`;
- state-root identity `24ccb31c649dc331010b6695a1bf733134c3d270806e0272eac6503a4459f5cb`;
- private-evidence-root identity `fffae44391734e070ef5dfdc8657f5f2af7756390cc03037d2936fc778c4ee45`;
- source `WINDOWS_CREDENTIAL_MANAGER:RAGNATELA/OANDA/PRACTICE`;
- expenditure USD 0; trading authority `NONE`;
- `decision=PENDING_OWNER_DECISION`; `approved_timestamp=null`.

An identical private pending copy was prepared outside Git at `%LOCALAPPDATA%\RAGNATELA\R6_5\R6-5-LIVE-AB-PROPOSED-001\private-authorization\authorization.pending.json`. Its SHA-256 is also `37f3a71d63ad41ff492e6213d1c041b83ee4eb169a728e0388c57fa873d35cb0`. It is a sibling of, not content within, the absent state and private-evidence roots. It cannot pass the executable `AUTHORIZED` receipt validator.

## Remaining launch-time gates

There is no engineering-candidate blocker. Live execution still requires a separate explicit owner decision, conversion of the private receipt to exact `AUTHORIZED` form with an aware approval timestamp, another clock/conflict/fresh-root check, and credential retrieval/validation from the approved source. Any mismatch stops execution. A successful 30-minute run could mechanically qualify transport behavior but cannot by itself establish remediation of rare HTTP 504 failures or 24/7 production reliability.
