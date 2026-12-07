# Twelve Data Entitlement and Cost Audit

Checked against official material on 2026-12-07. No API request, account creation, key use, subscription or purchase occurred.

| Requirement | Official evidence | Finding |
|---|---|---|
| XAU/USD | [Official XAU/USD page](https://twelvedata.com/markets/300755/commodity/xau-usd) identifies it as Commodity | Listed |
| XAG/USD | [Official XAG/USD page](https://twelvedata.com/markets/979600/commodity/xag-usd/historical-data) identifies it as Commodity | Listed |
| M5 OHLC | [`/time_series` documentation](https://twelvedata.com/docs/market-data/time-series) supports `5min` | Documented generally; not live-qualified for these symbols |
| Historical intraday | [Historical-price guide](https://support.twelvedata.com/en/articles/5656039-how-to-get-historical-prices) says intraday generally spans months/years, maximum outputsize 5000 | Exact metal depth requires entitled query |
| Timestamp | Time-series datetime is bar-open time; `timezone=UTC` is supported for intraday | Compatible representation if explicitly requested |
| Completed candle | [Delay guide](https://support.twelvedata.com/en/articles/5203307-data-delays) describes candles appearing after close | No OANDA-like response `complete` flag documented; exclusion logic required |
| Volume | Time-series docs say volume is unavailable for some instrument types | Metal volume semantics unverified |
| Bid/ask | Time-series schema documents OHLC, not bid/ask M5 components | Not equivalent to OANDA MBA |
| Authentication | API key query parameter is documented | Owner credential would be required |
| Credits | `/time_series` costs one credit per symbol | Two symbols per poll would cost two credits |
| Basic limits | [Pricing](https://twelvedata.com/pricing): 8 credits/minute, 800/day | A 60-second two-symbol poll would need 2,880/day |
| Basic entitlement | Pricing matrix: Commodity reference data Yes; Commodity market data **No** | Decisive zero-cost failure |
| Paid access | Commodity market data begins at Grow | Paid service prohibited in R6.3 |
| Storage | [Terms §2.2](https://twelvedata.com/terms) allows internal storage subject to tier; §2.3 limits cache duration; §12.5 requires deletion after termination | Exact retention must be contractually confirmed |
| Redistribution | Terms require an add-on or separate agreement | Public/research redistribution not authorized |

## Classification

`TWELVE_DATA_NOT_ELIGIBLE_AT_ZERO_COST`.

Even if Basic commodity data were available, two requests per minute would exceed the 800/day Basic cap during continuous collection. Current official pricing is stricter: Basic excludes commodity market data entirely. Consequently eligibility and access cannot be established within the zero-expenditure authorization, so no adapter was implemented and no credential was requested or used.
