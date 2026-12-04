# Data provider qualification

| Source | Instruments | Status | Limits |
|---|---|---|---|
| Supplied Federal Reserve Board H.15 | US02Y, US10Y, US10Y_REAL | Historical representation only | Date-level; no vintage/release-time certification. |
| Supplied Federal Reserve Board H.10 | broad USD proxy | Historical representation only | Not ICE DXY; prior-date descriptive use only. |
| External local OANDA store | XAUUSD, XAGUSD M5 midpoint | Read-only historical representation | User must provide authorized files and receipt/hash lineage; no redistribution claim. |
| Synthetic fixtures | XAUUSD/XAGUSD and test facts | Engineering tests only | Never provider evidence. |

Unsupported/unqualified: true DXY, US10Y2Y, breakeven, GSR, SPX, Nasdaq, VIX,
MOVE, COMEX gold, WTI, Brent and live real-yield collection. The registry preserves
their candidate/deferred identity without manufacturing symbols or measurements.

No paid data source was introduced, no credential was used and no provider request
was made during extraction.
