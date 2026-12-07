# R6.4 Database and Cursor Preservation

R6.4 adds no schema or SQL migration. Observation construction, deterministic signature, provider source, completed-candle validation and cursor compaction remain unchanged.

The unchanged service order remains: validate batch, persist request ledger, insert observations idempotently, persist cursor, close gaps, finish run. Existing injected persistence tests confirm no cursor advancement when cursor persistence fails. Existing recovery tests confirm failed collections remain failed, gaps later close without erasing history and duplicate observations are rejected.

The focused preservation run included R6.2 lease/fencing, Market Memory, observatory and provider-reliability suites: 90 passed and one established intentional 120-second real-time skip. Both complete suites also passed.

SQLite generation ownership, stale-generation rejection, bounded lease heartbeat, Market Memory as-of visibility and temporal-graph provenance code were not modified. Numerical fingerprints independently passed 74/74 on both Python versions.
