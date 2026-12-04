# RAGNATELA Provider Qualification

No live network provider is enabled in R2. The collector provider registry is empty unless an independently qualified adapter is explicitly supplied.

| Instrument | Current source | Qualification |
|---|---|---|
| XAUUSD, XAGUSD | Authorized external OANDA local store boundary | Adapter exists conceptually; not configured for R2 live collection |
| USD broad-index proxy | Federal Reserve Board H.10 | Historical supplied fixture only |
| US02Y, US10Y, US10Y real | Federal Reserve Board H.15 | Historical supplied fixture only |
| US10Y–US02Y spread | Derived from aligned H.15 facts | Historical-only, conditional on both observations |
| Gold/silver ratio | Derived | Unavailable until compatible XAUUSD and XAGUSD observations exist |
| S&P 500, Nasdaq 100, VIX, MOVE, WTI, Brent, COMEX GC | None | Explicitly unavailable |

Provider symbols are never synthesized. Market closures, stale values, connection loss and unsupported assets produce explicit status/gap records. No paid source, credential or licensed raw dataset was introduced.

Board fixture attribution follows the Board website reuse notice and identifies the official H.10 and H.15 releases without implying endorsement.
