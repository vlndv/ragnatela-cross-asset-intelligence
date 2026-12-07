# R6.4 Transport Baseline Audit

## R6.3 baseline

At commit `68c70cf14de5be628c3935e60c71de0c138f2776`, `ReadOnlyHttpsTransport.get` created a standard-library `HTTPSConnection` for every request and closed it in `finally`. It used `ssl.create_default_context`, one ten-second socket timeout, a two-million-byte response ceiling, a strict path allow-list and GET only. OANDA requests were sequential: XAUUSD then XAGUSD.

The OANDA parser requested `count`, `granularity=M5`, `price=MBA`, and `smooth=false`; skipped incomplete candles; required mid, bid and ask closes; retained provider price-count volume; and advanced the cursor only after the service persisted observations.

The collector, not the transport, owned retry. `ObservatoryConfig` retained three retries after the initial attempt, base delay one second, circuit threshold five and reset 300 seconds. `CollectorService.collect_provider` retained attempts 0–3 and delays 1/2/4.

## R6.4 deltas

- Retains `ReadOnlyHttpsTransport` and makes `PER_REQUEST` the explicit default.
- Adds a deterministic connection-factory seam used only by offline fixtures.
- Adds `PersistentReadOnlyHttpsTransport`, state, lock, generation and close lifecycle.
- Adds response framing validation for the experimental path.
- Adds connection and request-chain diagnostics and collector attempt-number persistence.
- Adds `CollectorService.close` so an explicitly selected future transport is released during normal service shutdown.

No provider symbol, endpoint, candle field, observation identity, cursor algorithm, database schema, lease fence, memory rule, graph rule or numerical algorithm changed.

## Timeout finding

The existing ten-second argument is passed to `HTTPSConnection` and its socket operations. It bounds connect and individual blocking socket operations but is not a proven ten-second end-to-end wall-clock deadline across connect, headers and body. R6.4 did not silently alter that frozen behavior. A true total deadline remains a separately versioned protocol proposal.
