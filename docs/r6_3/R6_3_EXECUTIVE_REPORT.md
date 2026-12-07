# R6.3 Provider Reliability Executive Report

Research identity: `RAGNATELA_R6_3_PROVIDER_RELIABILITY_V1`.

## Decision

- Investigation: `R6_3_PROVIDER_RESEARCH_PASS`.
- Twelve Data: `TWELVE_DATA_NOT_ELIGIBLE_AT_ZERO_COST`.
- OANDA: `OANDA_REMEDIATION_REQUIRED`; retain it as the primary metals source while applying diagnostic and transport remediation in a future candidate.
- Architecture: Option A, OANDA primary only with improved diagnostics. Reconsider Option B only after separately authorized, paid/licensed Twelve Data access or a different zero-cost candidate is qualified.

## Evidence-led conclusions

The two exhausted R6.2 collections contained eight failed HTTP requests. Every one returned HTTP 504 in 5.187–5.758 seconds, before the configured ten-second client timeout. This establishes an HTTP gateway response, not a client-side timeout. It does not identify which upstream gateway or service failed because response headers and OANDA `RequestID` values were not retained.

The incidents did not isolate to one instrument: failures occurred on both XAU_USD and XAG_USD. Several XAU requests succeeded in the same collection attempts in which XAG returned 504. Frozen 1/2/4-second retry delays were followed, each sequence exhausted four attempts, each gap closed on the next successful collection, and the five-cycle circuit threshold was never reached.

The client creates a new TCP/TLS connection for every instrument request. OANDA's [official best practices](https://developer.oanda.com/rest-live-v20/best-practices/) recommend persistent connections because connection setup is expensive. This is a credible reliability improvement opportunity, but the R6.2 evidence cannot prove that connection churn caused the 504s.

Twelve Data documents XAU/USD and XAG/USD commodity symbols, M5 time series and UTC output. It does not expose an OANDA-equivalent explicit `complete` flag or documented bid/ask M5 candles. More importantly, its [current pricing matrix](https://twelvedata.com/pricing) marks commodity market data unavailable on Basic; paid Grow or above is required. No key was supplied and no live request was made.

## Engineering result

Diagnostic-only changes capture bounded request duration, sanitized path, M5 granularity, connection policy, safe `RequestID`/`X-Request-ID`, `Retry-After`, and failure class. Frozen retry and circuit semantics are unchanged. A read-only reconstruction tool and seven deterministic R6.3 fault tests were added. Full regression passed 298 tests with one intentional real-time skip on both Python 3.11.16 and 3.14.9; numerical certification passed 74/74 on both.

No R6.2 state/evidence was written, no Twelve Data adapter was activated or implemented, no new provider request was sent, and no endurance run or paid service was initiated.
