# SQLite Persistence Validation

Schema v2 adds an append-only, redacted `provider_requests` ledger to the existing R2 database. Migration from schema v1 is additive and preserves observations. The single-writer service retains provider cursors, collection runs, gaps, heartbeats, relationships, graph records and prospective outcomes.

Final supervised state: 156 observations, 12 network requests, eight relationships, eight graph edges, zero duplicate inserts, zero failed runs and `PRAGMA integrity_check = ok`. Cursor recovery was demonstrated across three independent collector processes. A replayed unchanged page inserted zero observations.

Observation deduplication compares provider identity, source symbol/time, timeframe, basis, numeric fields and quality flags, so receipt or run identity cannot turn an unchanged value into a duplicate. A changed same-date official value remains eligible as a documented revision.
