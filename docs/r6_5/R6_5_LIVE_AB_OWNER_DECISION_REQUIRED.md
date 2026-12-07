# R6.5 Live A/B Owner Decision Required

Current decision: `PENDING_OWNER_DECISION`

This document is not authorization. The owner must provide a separate, explicit decision after reviewing the candidate, protocol, final R6.2 PARTIAL result, budget and limitations.

## Exact authorization statement

The owner may issue the following statement with a real offset-aware UTC approval timestamp. No other field may be changed under protocol V1.

> **AUTHORIZED — RAGNATELA R6.5 bounded live transport comparison.** I authorize run `R6-5-LIVE-AB-PROPOSED-001` using executable candidate `e24abbbc3474a29f199da34a106e072afb9a6c15`, candidate tree `d39e48529bde10d46181f72c8cb2646598196b5a`, protocol `RAGNATELA_R6_5_LIVE_TRANSPORT_AB_V1`, and protocol fingerprint `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`. Approved timestamp: `[OFFSET-AWARE UTC TIMESTAMP]`. I bind the run to state root `C:\Users\valen\AppData\Local\RAGNATELA\R6_5\R6-5-LIVE-AB-PROPOSED-001\state` (identity `24ccb31c649dc331010b6695a1bf733134c3d270806e0272eac6503a4459f5cb`) and private evidence root `C:\Users\valen\AppData\Local\RAGNATELA\R6_5\R6-5-LIVE-AB-PROPOSED-001\private-evidence` (identity `fffae44391734e070ef5dfdc8657f5f2af7756390cc03037d2936fc778c4ee45`). The only credential source authorized is `WINDOWS_CREDENTIAL_MANAGER:RAGNATELA/OANDA/PRACTICE`. The only live routes authorized are read-only GET `/v3/instruments/XAU_USD/candles` and `/v3/instruments/XAG_USD/candles` with `count=48`, `granularity=M5`, `price=MBA`, `smooth=false`, completed candles only. I authorize the balanced sequential crossover of `PER_REQUEST` and `PERSISTENT_EXPERIMENTAL`: thirty one-minute blocks, odd A-then-B and even B-then-A, maximum 1,800 seconds and maximum 480 transmitted GET attempts including all retries. The frozen initial-plus-three-attempt policy, delays 1/2/4 seconds, five-exhausted-cycle circuit threshold, 300-second reset, failure history, deadline and request accounting must not change. The run must bind an immutable UTC start and deadline at launch; recovery must not extend the deadline, repeat completed blocks, reset budget or hide failures. Owner stop, unsafe clock, authorization drift, ownership loss, forbidden route, budget refusal, evidence failure or credential failure must stop new requests and be classified. Expenditure ceiling is USD 0. Trading/account/order/trade/position authority is `NONE`. This authorization does not permit production activation, automatic failover, a 24-hour run, public API exposure, paid access, Task Scheduler/service installation or merge to main.

## Receipt action after explicit approval

Only after the separate statement is received may a private receipt be changed to:

- `decision: AUTHORIZED`;
- `approved_timestamp: <the exact aware timestamp in the owner statement>`;
- every other field exactly equal to `R6_5_OWNER_AUTHORIZATION_DRAFT.json`.

The executable validator must then confirm the receipt digest, candidate/tree/fingerprint, fresh roots, synchronized clock, no conflicting collector, exact routes, and approved Credential Manager source before any network request. An approval for R6.2, R6.4 engineering or R6.5 preparation is not reusable.

## Evidence limitation accepted by the decision

The 30-minute comparison can test mechanical compatibility, connection reuse, request accounting, stale-socket behavior, data equivalence and bounded resource use. If no HTTP 504 occurs, gateway improvement must be classified `NOT_ESTABLISHED_NO_HTTP_504_EVENTS`. It cannot prove that persistent HTTPS remediates the final R6.2 provider failures or is ready for production.
