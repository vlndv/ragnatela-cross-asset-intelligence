# R6.5 Data Equivalence Protocol

For each matched arm/block window, canonicalize completed observations by provider, instrument and candle start time. Compare:

- XAU_USD/XAG_USD mapping;
- M5 interval and UTC timestamp;
- `complete=true` eligibility;
- bid, mid and ask OHLC decimal text/value;
- provider price-count volume;
- ordering and deterministic observation identity;
- cursor contents after durable persistence.

Reject incomplete, future or malformed MBA candles identically in both arms. Do not store raw provider candle bodies in public evidence.

Request timing can straddle a new M5 close. A candle appearing only in the later arm is timing-eligible, not automatically inconsistent. Equivalence analysis therefore compares the intersection of eligible completed candle timestamps and reports timing-only additions separately. It must not rewrite one arm or blend records.

Mandatory failures include different interpretation of the same canonical candle, duplicate identity admission, cursor regression, future/incomplete admission, provider-provenance loss or database divergence unexplained by request timing.

Existing parser, idempotence, Market Memory and graph tests pass without fingerprint changes.
