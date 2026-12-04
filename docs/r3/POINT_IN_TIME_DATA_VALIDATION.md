# Point-in-Time Data Validation

Every record separates source timestamp, receipt timestamp and first-available timestamp. OANDA recovered candles use the collection cycle as first availability and carry `RETROSPECTIVELY_RECOVERED`; Board rows use conservative receipt availability. Future-receipt records fail contract validation.

Playback at 01:20Z with knowledge cutoff 01:27Z returned zero observations and zero edges. The same valid interval with knowledge cutoff 01:28:30Z returned five available observations and four graph edges. This proves that historical display does not expose records created later.

Intraday and daily rows are partitioned by timeframe. The live processor requires at least four exactly matching source timestamps before computing returns. No future fill or stale daily/intraday join is used.
