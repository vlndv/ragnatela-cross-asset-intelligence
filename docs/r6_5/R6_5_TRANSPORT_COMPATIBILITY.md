# R6.5 Transport Compatibility

Both arms implement the same read-only `get`, parse-status, ledger-drain and close contract. The R6.5 wrapper verifies exact path/query equality before consuming budget and delegating.

| Invariant | A | B |
|---|---|---|
| TLS default context | preserved | preserved |
| Host/path allow-list | same | same |
| GET only | same | same |
| M5/count/MBA/smooth parameters | same | same |
| Application retries | collector 0–3 | collector 0–3 |
| Hidden retry | none | none |
| Connection generation | one generation per request | monotonic generation per established connection |
| 504 outcome | failed HTTP attempt | failed HTTP attempt |
| Completed-candle parser | identical | identical |

R6.5 adds comparable connection-state diagnostics. Persistent mode additionally exposes connection age, idle duration, reuse and request count. Per-request mode closes each numbered generation after its request.

The ten-second timeout remains a socket-operation timeout, not an end-to-end wall-clock guarantee. R6.5 does not alter it.
