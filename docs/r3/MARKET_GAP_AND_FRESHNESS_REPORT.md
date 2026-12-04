# Market Gap and Freshness Report

The supervised window recorded zero provider failures and zero explicit data gaps. That is a measured result for the short trial, not evidence that gaps will never occur.

OANDA observations older than 15 minutes are stored as `STALE`/closed historical recovery; recent completed candles are `QUALIFIED`. The terminal recomputes display age and never presents an old latest record as current. Board daily rows are `PARTIAL`, delayed and non-intraday. `ND`, outage, closure and source-unavailable states are never mapped to bullish, bearish or neutral.

Any provider failure creates a durable open gap, bounded retry count and circuit-breaker state. Market-closed batches create a `MARKET_CLOSED` gap rather than a fabricated value. These failure paths are deterministic tests, because no authentic outage happened during the supervised window.
