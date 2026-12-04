# RAGNATELA R3 Comprehensive Report

## Scope and isolation

R3 is based on published V1 commit `5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7` and tree `38a5242fd25ea0b6155c0e4b1079e93b9250bdd1`. Work is isolated on `research/r3-live-provider-qualification`. The certified numerical modules were not edited. The live implementation uses only Python's standard HTTPS client and has no runtime dependency or provider SDK.

## Implemented flow

Configuration explicitly enables each provider. A pinned HTTPS host/path transport permits GET only, caps response size and timeout, rejects redirects, and writes a redacted request ledger. Provider cursors, successful-run cadence, ingestion runs, gaps, request records and heartbeats are durable in SQLite schema v2. Exact replayed provider values are rejected independently of receipt/run identity. Completed compatible observations feed the existing analytics, append-only relationship memory and temporal graph.

OANDA requests only `/v3/instruments/XAU_USD/candles` and `/v3/instruments/XAG_USD/candles` with `granularity=M5` and `price=MBA`. The adapter skips incomplete candles and labels provider volume as a price/tick count, midpoint as non-executable, and recovered history as retrospective. It never constructs an account, order, trade or position route.

Board H.10/H.15 adapters use official DDP CSV packages. Observation date and first-known/receipt time are separate. Values are marked delayed, daily and partial because the package does not expose a per-row release timestamp. `ND` is missing, never neutral. Same-date changed values are flagged as revisions.

## Authentic supervised evidence

The observed source window is 2026-11-02 through 2026-12-04, but this mixes delayed daily history and the bounded M5 page. The genuinely collected metal candle coverage is 2026-12-03 20:30Z through 2026-12-04 01:30Z. The network qualification window was 2026-12-04 01:28:05.946157Z through 01:37:01.669658Z. It is not a 24-hour soak.

The database contains 156 observations, eight relationships, eight graph edges, zero duplicates, zero recorded gaps, zero prospective events and zero mature forward outcomes. `PRAGMA integrity_check` returned `ok`. Backup and restore reproduced 153 observations and eight request records at the backup checkpoint; three later observations were intentionally collected after that checkpoint. Five Parquet exports reproduced 48 XAU, 48 XAG, 18 US02Y, 18 US10Y and 18 H.10 rows and were queryable with DuckDB.

## Operations

The continuous collector remained active while the dashboard was closed. The final timed lifecycle ran from 01:36:00.742175Z to 01:37:21.865560Z (81.123 seconds), then reported `STOPPED`. Final metrics were 0.59375 process CPU seconds, 37,011,456 bytes working set and a 458,752-byte SQLite file. These bounded numbers do not establish long-duration capacity.

A crash exercise terminated only the verified Python PID recorded in a dedicated test lease. The next continuous start archived `collector.lease.json.stale.1796348305` after the configured three-second stale interval, acquired a new lease and stopped cleanly. Automatic boot startup was not installed. The task generator rejects LocalSystem and requires an operator-supplied dedicated-account SID.

## Validation and limitations

Final CPython 3.11.16: 232 passed in 20.98 seconds. Final CPython 3.14.9: 232 passed in 23.01 seconds. Focused unchanged R3-R10/R12 assertions: 74 passed. Ruff: pass. Wheel/sdist/Twine/license/import: pass.

OANDA licensed data is retained for the owner's internal research only and is excluded from Git. The Board's broad index is not ICE DXY. H.10/H.15 are delayed daily series and are never synchronized with M5 metals as intraday relationships. No alpha, causality, profitability, or execution claim is made.
