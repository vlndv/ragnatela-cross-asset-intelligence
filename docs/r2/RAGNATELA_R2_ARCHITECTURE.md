# RAGNATELA R2 Architecture

R2 adds a local-first observatory around, not inside, the certified V1 numerical modules.

```text
qualified read-only providers
  -> validation and point-in-time checks
  -> single-writer collector
  -> SQLite operational history
  -> versioned relationship analytics
  -> relational temporal graph
  -> deterministic research retrieval
  -> read-only Textual terminal dashboard
```

The collector owns writes, process lease, retries, circuit breakers, cursors, gaps and heartbeat. The dashboard opens SQLite read-only and never starts or stops collection. SQLite is authoritative for operational state. Optional Parquet partitions are derived archival/query artifacts; DuckDB is an optional read-only research engine over those partitions.

New R2 modules use their own schema and algorithm versions. No certified R3–R10 formula was edited. Relationship records are descriptive and append-only, include availability, source identities, window, sample count, algorithm version, quality and deterministic fingerprint. Graph edges reference those calculation records and explicitly carry `causal_claim: false`.

There are no broker, position, sizing, order, model-inference or execution interfaces.
