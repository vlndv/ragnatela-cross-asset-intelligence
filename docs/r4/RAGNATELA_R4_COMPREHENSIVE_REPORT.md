# RAGNATELA R4 Comprehensive Report

## Boundary

R4 started from R3 commit `1331074dff6289b5e557856df963a88593ba1c59` and tree `b2e30c366e2cdceddbf08421919c80b51c94f3b3`. Remote main remained `5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7`. Work is isolated on `research/r4-market-memory-graph-api`.

## Implementation

R3 collection, provider, analytics, playback and deterministic research machinery was reused. Schema v3 adds revision lineage, event state history and operational alerts without replacing existing tables. `market_memory.py` provides bounded filtering, pagination, information cutoffs and version selection. `intelligence_snapshot.py` separates the deterministic research identity from the noncanonical generation timestamp. The existing WSGI API now serves authenticated, versioned, read-only database projections. Graph edges retain relationship IDs, source observation IDs, input fingerprints, calculation versions and noncausal scientific qualification.

## Operational evidence

The private state copy migrated from 156 to 254 records while retaining integrity. Final source counts are 194 OANDA practice candles, 18 H.10 observations, 36 H.15 observations and six RAGNATELA-derived observations. All 22 lifetime request-ledger records are successful; R4 added ten zero-cost GETs. The 140.345786-second supervised run produced no gaps or failed collection runs. A restart at `2026-12-04T11:08:23.474514Z` retained cursors and correctly rate-limited all providers without requests or duplicates.

## Limits

No four-hour gate or 24-hour soak elapsed. Startup specifications are generated only and were not installed. No scientific alpha, causal relationship, execution authorization or production readiness is asserted. Raw private provider observations, databases, backups, tokens and protected project evidence remain outside Git.
