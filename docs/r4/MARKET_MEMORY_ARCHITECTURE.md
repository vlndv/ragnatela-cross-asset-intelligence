# Market Memory Architecture

`RAGNATELA_MARKET_MEMORY_V1` is a service layer over the existing single-writer SQLite store. Collectors remain the only operational writers. API, dashboard and external consumers open SQLite read-only through the service layer; they never receive a connection or database path.

Queries accept instrument, timeframe, source, price basis, valid-time range, information cutoff, quality, version selection, limit and cursor. Page size is capped at 500. `AS_KNOWN` hides revisions not recorded by the information cutoff; `LATEST` returns the latest stored version; `ALL` exposes auditable revision history. Empty results return `NO_MATCHING_OBSERVATIONS` rather than invented neutral values.

Schema v3 adds only `observation_revisions`, `event_state_history` and `operational_alerts`. Existing observations, relationships, graph records, cursors and requests remain intact.
