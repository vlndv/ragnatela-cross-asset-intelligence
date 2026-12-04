# RAGNATELA R3 Provider Qualification

| Canonical instrument | Actual source | Provider identity | Frequency | R3 classification |
|---|---|---|---|---|
| XAUUSD | OANDA practice completed candles | `XAU_USD` | M5 | `CURRENT_PERIODIC_QUALIFIED` |
| XAGUSD | OANDA practice completed candles | `XAG_USD` | M5 | `CURRENT_PERIODIC_QUALIFIED` |
| USD_INDEX_PROXY_FED_BROAD | Board H.10 nominal broad dollar index | `JRXWTFB_N.B` | D1 delayed | `DELAYED_OFFICIAL_QUALIFIED` |
| US02Y | Board H.15 nominal Treasury CMT | `RIFLGFCY02_N.B` | D1 delayed | `DELAYED_OFFICIAL_QUALIFIED` |
| US10Y | Board H.15 nominal Treasury CMT | `RIFLGFCY10_N.B` | D1 delayed | `DELAYED_OFFICIAL_QUALIFIED` |
| US10Y_REAL | none | none | none | `SOURCE_UNAVAILABLE` |
| SP500, NASDAQ100, VIX, MOVE, WTI, BRENT, COMEX_GC | none qualified in R3 | none | none | `SOURCE_UNAVAILABLE` |

OANDA documents a 120-request/second REST ceiling, 20 active streams and two new connections/second. R3 uses no stream and schedules candle collection no more frequently than once per 60 seconds. H.10/H.15 collection is scheduled no more frequently than once per six hours. The Board packages are expected to change at daily release cadence, not every collector cycle.

OANDA's API license describes the data as licensed material for internal research and prohibits third-party redistribution. R3 therefore stores it only in operator-controlled local state and publishes no raw data. Official Board material is cited to the Board without endorsement under the Board disclaimer.

Sources: [OANDA development guide](https://developer.oanda.com/rest-live-v20/development-guide/), [OANDA API license](https://legal.oanda.com/oc/api_license_agreement_oc/en), [Board H.10 DDP](https://www.federalreserve.gov/datadownload/Choose.aspx?rel=H10), [Board H.15 DDP](https://www.federalreserve.gov/datadownload/Choose.aspx?rel=H15), [Board disclaimer](https://www.federalreserve.gov/disclaimer.htm).
