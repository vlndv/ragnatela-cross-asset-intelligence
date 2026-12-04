# OANDA Read-Only Qualification

The adapter connected successfully to the practice host with the owner's existing authorized token. It made GET requests only to the two allow-listed instrument candle paths. The transport has no generic method selector, rejects every path outside its immutable allow-list, rejects redirects, validates TLS, caps responses at 2 MB and uses a ten-second timeout. Account IDs are neither requested nor stored.

`price=MBA` returned authentic midpoint, bid and ask components. Forty-nine completed M5 candles per instrument were retained. Incomplete candles were skipped. The latest qualified values were available with an eight-to-nine minute source age during the first cycle. Midpoint is labeled non-executable and volume is labeled a provider price/tick count.

OANDA documents 120 REST requests/second and no more than two new connections/second. R3's 60-second provider cadence is materially below those limits. Streaming was not qualified or enabled. The applicable API license permits internal research but restricts third-party redistribution; raw OANDA data, SQLite, Parquet and backups are excluded from Git.

No balance, position, order, trade or transaction endpoint was requested. No broker mutation was attempted.
