# R6.4 Final Engineering Validation

Engineering candidate: `00f62c9ce39752210e3697eebc78527ffc8300b8`

Tree: `dc9f9949d549721ad007a449e989b54f470354b5`

## Final gate matrix

| Gate | Result | Evidence |
|---|---|---|
| HTTPS connection reuse | PASS | real local TLS, 2/10 requests over one accepted connection |
| Connection recreation | PASS | close, idle close, EOF, reset, timeout and framing cases |
| Serialized access | PASS | concurrent server maximum active requests = 1 |
| TLS security | PASS | hostname checking and `CERT_REQUIRED`; untrusted cert rejected |
| GET-only enforcement | PASS | only `get`; forbidden account/order path rejected |
| Retry budget | PASS | unchanged attempts 0–3 and delays 1/2/4 |
| Circuit semantics | PASS | unchanged threshold 5/reset 300; deterministic tests pass |
| HTTP 504 visibility | PASS | failed status and gateway classification retained |
| RequestID diagnostics | PASS | printable bounded header only |
| Credential protection | PASS | repr/ledger test and secret scan |
| Observation deduplication | PASS | complete regression and R6.3 recovery test |
| Cursor persistence | PASS | injected failure does not advance cursor |
| SQLite fencing | PASS | R6.2 fencing suite in both full runs |
| Market Memory | PASS | preservation suite and full runs |
| Temporal graph | PASS | full regression and 74/74 numerical certification |
| Numerical certification | PASS | 74/74 on Python 3.11 and 3.14 |
| Python regression | PASS | 328 passed, 1 intentional skip on each version |
| Frozen R6.2 evidence | PASS | untouched; active process not disturbed |
| Live OANDA traffic | PASS | zero R6.4 live requests |
| Production activation | PASS | none |

## Mandatory questions

1. **What implementation was selected?** A separate synchronous `PersistentReadOnlyHttpsTransport` subclass, one connection and one lock, selected only by `PERSISTENT_EXPERIMENTAL`; the existing class remains `PER_REQUEST` by default.
2. **What files changed?** The authoritative list is `files_changed.txt`: two source files, one test file, one qualification tool and 24 evidence-package files.
3. **Does it reuse a real HTTPS connection?** Yes. The localhost TLS server counted one accepted connection for 2 and for 10 sequential GETs.
4. **How many connections in A/B?** 10 in per-request mode and 1 in persistent mode for 10 GETs per arm.
5. **Does TLS verification remain enabled?** Yes. The default uses `ssl.create_default_context`; the test trust context asserts hostname checking and `CERT_REQUIRED`.
6. **Can unauthorized endpoints be reached?** No through this interface. A path must match the existing frozen allow-list before a connection is used; redirects are rejected.
7. **How are simultaneous requests serialized?** A per-instance `threading.Lock` covers connection establishment and the complete request/response exchange.
8. **What invalidates a connection?** Establishment/TLS/socket/protocol errors, incomplete or oversized bodies, server-directed close and explicit shutdown.
9. **When is recreation allowed?** Only when a later caller invokes `get` and no reusable connection exists.
10. **Does recreation consume an additional application retry?** No. Recreation itself sends no GET; the collector's invocation is the attempt.
11. **Are HTTP 504 failures visible?** Yes, as failed ledger entries with status 504 and `UPSTREAM_GATEWAY_HTTP_STATUS`.
12. **Are four attempts and circuit policies unchanged?** Yes: attempts 0–3, 1/2/4 delays, five exhausted collections, 300-second reset.
13. **Can a partial response contaminate the next request?** No. Declared length is checked; incomplete framing invalidates and closes the connection before reuse.
14. **What if the server closes an idle connection?** The first unaware request can fail visibly; it is not replayed. The following collector-authorized attempt recreates.
15. **What happens on TCP reset?** The request fails as client transport, the connection is invalidated, and the lock is released.
16. **What happens on TLS failure?** The request fails as client transport, generation does not increment and no GET is sent.
17. **Is shutdown deterministic?** Yes. Close is serialized/idempotent; context exit and collector close release the socket; requests after close fail.
18. **Are background workers introduced?** No.
19. **Are diagnostics sanitized?** Yes. Paths are allow-listed, response header strings are printable/bounded and query credentials/bodies are excluded.
20. **Are credentials excluded from evidence?** Yes. Authorization is repr-hidden and never copied into ledger or reports; no real credential was read.
21. **Are completed-candle semantics unchanged?** Yes. Existing `complete`, cutoff, MBA and M5 parsing is unchanged.
22. **Are observation identities unchanged?** Yes. The candle signature and observation construction are unchanged.
23. **Are provider cursors protected?** Yes. Cursor writes remain after observation persistence; the injected failure case passes.
24. **Does SQLite fencing remain effective?** Yes. The unchanged generation-fencing suite passes.
25. **Are Market Memory snapshots unchanged?** Yes. No Market Memory code changed and all tests/fingerprints pass.
26. **Are temporal graph records unchanged?** Yes. No graph code/schema changed and all tests/fingerprints pass.
27. **Did numerical certification pass 74/74 on both versions?** Yes.
28. **Did complete Python regression pass?** Yes, 328 passed with one established intentional real-time skip on each interpreter.
29. **Did local HTTPS integration pass?** Yes, all 30 focused cases passed.
30. **Did package and security validation pass?** Yes: build, Twine, installed import, Bandit, dependency audit and reviewed secret scan. Candidate paths pass Ruff; legacy repo-wide Ruff debt is separately disclosed.
31. **Was R6.2 preserved?** Yes. It was active before its deadline and was left running and untouched; no final R6.2 classification is inferred here.
32. **Were live OANDA requests sent?** No R6.4 request was sent. The pre-existing protected R6.2 process was not controlled by R6.4.
33. **Was a paid service used?** No; expenditure was USD 0.
34. **Was persistent mode activated in production?** No.
35. **What is the immutable R6.4 candidate SHA?** `00f62c9ce39752210e3697eebc78527ffc8300b8`.
36. **What must the owner approve before live comparison?** A new receipt binding run/candidate/protocol/policies, practice host, XAUUSD/XAGUSD M5 scope, credential source, isolated roots, duration, absolute request budget, USD 0, no trading, stop/recovery rules and UTC approval.

## Classification

`R6_4_PERSISTENT_HTTPS_ENGINEERING_PASS`

`R6_4_READY_FOR_OWNER_LIVE_QUALIFICATION_REVIEW`

`LIVE_OANDA_QUALIFICATION_NOT_AUTHORIZED`

`LIVE_OANDA_QUALIFICATION_NOT_EXECUTED`

`NEW_24H_ENDURANCE_NOT_AUTHORIZED`

`PERSISTENT_TRANSPORT_NOT_PRODUCTION_ACTIVATED`
