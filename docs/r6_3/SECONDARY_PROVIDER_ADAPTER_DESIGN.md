# Secondary Provider Adapter Design

Status: design only. Implementation is blocked because Twelve Data commodity market data is not available on the free Basic tier and no owner-approved credential or paid entitlement exists.

## Proposed contract

- Provider ID: `TWELVE_DATA_COMMODITY_CANDLES_EXPERIMENTAL`.
- Explicit mappings: `XAU/USD -> XAUUSD`, `XAG/USD -> XAGUSD`.
- Endpoint allow-list: GET `/time_series` only.
- Required query: `interval=5min`, `timezone=UTC`, bounded `outputsize`, ascending deterministic processing.
- Credential: dedicated secret provider; never argv, logs, SQLite or fixtures.
- Price basis: `TWELVE_DATA_COMMODITY_AGGREGATE_OHLC`, never OANDA MBA.
- Completion: reject the current/open five-minute interval and apply a documented publication-delay buffer; retain source bar-open timestamp.
- Identity: provider ID, symbol, interval-start UTC, price basis and canonical payload fingerprint.
- Cursor: per-provider/per-symbol last durable timestamp plus fingerprint; advance only after fenced persistence.
- Pagination: bounded explicit start/end windows with overlap and deterministic deduplication.
- Retry: bounded and provider-specific only under a newly authorized protocol.
- Provenance: source time, reception time, symbol, entitlement classification and request ledger retained.

## Safety invariants

The adapter must use existing SQLite generation fencing, GET-only transport, queue limits, secret redaction and separate source identity. It must not write to an OANDA series, close an OANDA gap, or cause downstream code to treat aggregate OHLC as OANDA mid/bid/ask.

## Admission gates before implementation/live use

1. Owner accepts Twelve Data terms for the intended internal research and retention.
2. Owner approves a zero-cost entitlement or explicitly changes the expenditure ceiling in a new authorization; R6.3 does neither.
3. Dedicated credential and request budget are supplied.
4. Synthetic parser, completion, pagination, deduplication, fencing and secret tests pass.
5. A fresh provider qualification run is authorized.
