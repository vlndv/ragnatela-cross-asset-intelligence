# RAGNATELA_R6_5_LIVE_TRANSPORT_AB_V1

Status: frozen preparation protocol; live execution not authorized.

Candidate: `e24abbbc3474a29f199da34a106e072afb9a6c15`

Tree: `d39e48529bde10d46181f72c8cb2646598196b5a`

Fingerprint: `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`

## Scope

Provider `OANDA_PRACTICE_CANDLES`; exact routes `/v3/instruments/XAU_USD/candles` and `/v3/instruments/XAG_USD/candles`; `count=48`, `granularity=M5`, `price=MBA`, `smooth=false`; completed candles only.

Arms: `PER_REQUEST` and `PERSISTENT_EXPERIMENTAL`. Odd blocks A→B; even blocks B→A. Thirty blocks at 60-second nominal offsets, maximum duration 1,800 seconds. Sequential only; no catch-up overlap.

## Frozen control policy

Initial attempt plus three retries; maximum four collection attempts; delays 1, 2 and 4 seconds. Circuit opens after five exhausted collections and resets after 300 seconds. Socket timeout remains 10 seconds per socket operation. No transport-level GET replay.

Scheduled no-retry GETs: 120. Absolute transmitted-GET ceiling: 480. The guard fails before the 481st delegation. Reconnection without a GET is separately counted; a later GET consumes budget.

## Evidence

Record UTC request/response, monotonic duration, run/block/order/policy/provider/instrument/timeframe/chain/attempt, sanitized route, HTTP status/failure, RequestID, Retry-After, connection generation/state/reuse/recreation/age/idle/requests, collector result, gap and recovery. Public evidence excludes authorization and raw candle bodies.

## Mandatory gates

An executable preflight must validate an `AUTHORIZED` receipt, candidate/tree/fingerprint, Windows Time synchronized with absolute offset ≤2 seconds, fresh bound roots, no conflicting collector, the approved Credential Manager source, exact routes/parameters, TLS, budget and ownership fencing. During execution, any authorization drift, ownership loss, forbidden request, budget refusal, evidence failure, unsafe clock, deadline or owner stop terminates new requests and classifies the interruption.

## Analysis

Report raw counts and fixed denominators. Include every 504, stale socket and retry. Use Wilson intervals where meaningful and incident clusters for interpretation. No 504 yields `NOT_ESTABLISHED_NO_HTTP_504_EVENTS`. A short comparison cannot establish 24/7 reliability or remediation.

## Preservation and authority

Fresh research roots only. No R6.2 reuse, no Federal Reserve arm, no order/account/trade/position endpoint, no public API, no paid service, USD 0, no trading authority, no production activation and no 24-hour run. Any change requires a new protocol identity and owner receipt.
