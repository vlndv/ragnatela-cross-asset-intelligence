# RAGNATELA Storage Schema

SQLite schema version 1 contains:

- `collection_runs`: provider-cycle receipts and counts.
- `observations`: immutable, deduplicated records with source, receipt and first-available times, basis, OHLCV/bid/ask/value, market/freshness/quality and run identity.
- `provider_cursors`: restart-safe per-provider checkpoints.
- `data_gaps`: closures, source failures and unresolved outages.
- `relationships`: append-only analytical history.
- `graph_nodes`, `graph_edges`: bitemporal relational graph records.
- `prospective_events`, `prospective_outcomes`: frozen input snapshots and pending/matured horizons.
- `service_heartbeats`: process and resource state.
- `research_documents` plus FTS5 where available.

WAL mode, full synchronous durability, immediate writer transactions, foreign keys, deterministic record IDs and a sole collector writer are enforced. Read-only consumers use SQLite URI `mode=ro`.

Backups use SQLite's online backup API and restoration verifies `PRAGMA integrity_check` before an atomic replacement. Optional Parquet export writes temporary Zstandard partitions and atomically renames them under `instrument=/year=/month=`. DuckDB accepts a single read-only `SELECT` over Parquet. PyArrow and DuckDB remain optional extras.

Provider-derived data may be retained locally only under its applicable terms and is not automatically approved for public redistribution.
