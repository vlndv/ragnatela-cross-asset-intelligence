# RAGNATELA Data Quality Report

R2 enforces timezone-aware UTC normalization, separate source/receipt/first-available times, no future-available input, exact provider identity, deterministic ordering and duplicate suppression.

Quality states are `QUALIFIED`, `PARTIAL`, `STALE`, `MISSING`, `REJECTED` and `UNSUPPORTED`. Market status is stored separately. Provider closure and outage are not treated as neutral signals.

Current limitations:

- no live provider is connected;
- Board observations are historical supplied fixtures, not continuous feeds;
- XAUUSD/XAGUSD local-store access is unconfigured;
- most requested assets are unavailable;
- cross-market holiday/calendar synchronization requires a qualified provider calendar;
- optional Parquet/DuckDB paths require separately installed dependencies;
- statistical results are descriptive, potentially dependent and not predictive qualification;
- Windows sleep/shutdown/network gaps remain unavoidable and explicit.

No scientific label was upgraded. `NO_DEFENSIBLE_CANDIDATE` remains applicable.
