# RAGNATELA R3 Executive Report

R3 qualifies three explicitly configured, read-only provider adapters: OANDA practice completed M5 candles for XAUUSD and XAGUSD, the Federal Reserve Board H.10 nominal broad dollar index, and the Board H.15 two- and ten-year nominal Treasury constant-maturity yields. OANDA pricing streaming and account-state access were not enabled. The Board series are delayed daily observations, not intraday quotes. US10Y real yield and all Priority C instruments remain unavailable.

The supervised qualification stored 156 authentic/derived observations: 49 XAUUSD, 49 XAGUSD, 18 H.10 broad-dollar, 18 US02Y, 18 US10Y, three gold/silver ratios and one 10Y-minus-2Y spread. Twelve bounded GET requests returned HTTP 200, transferred 137,225 bytes, incurred USD 0 estimated expenditure, and recorded no failures. No raw provider payload is committed.

The append-only processor persisted eight synchronized descriptive relationships and eight graph edges. It registered no prospective event because no eligible latest-interval divergence occurred; therefore no forward outcome matured. Historical playback proved that records and graph edges are absent before their recorded availability time. Deterministic research retrieval over the live database was operational.

Engineering qualification: 232 tests passed on CPython 3.11.16 and 3.14.9; the focused R3-R10/R12 fingerprint suite passed 74 tests; Ruff passed; wheel, sdist, metadata, Apache-2.0 inclusion and isolated wheel import passed. A timed Windows run lasted 81.123 seconds and stopped gracefully. A separately supervised forced-process termination left a lease, which was recovered only after the configured stale interval. No Task Scheduler task was installed.

Classification: `R3_LIVE_PROVIDER_ENGINEERING_PASS`, `R3_RESEARCH_ONLY`, `NOT_24_7_SOAK_QUALIFIED`, `NO_DEFENSIBLE_CANDIDATE`, `NOT_AUTHORIZED_FOR_BROKER_EXECUTION`.
