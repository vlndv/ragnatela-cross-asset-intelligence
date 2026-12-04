# OANDA Bounded Connectivity Results

`OANDA_READ_ONLY_MARKET_DATA_QUALIFIED`.

The owner-provisioned Windows Credential Manager entry passed the secret-safe diagnostic at
`2026-12-04T13:56:09.389504Z`, `2026-12-04T13:57:45.480373Z`,
`2026-12-04T14:10:57.881324Z` and `2026-12-04T16:18:22.213101Z`. Authentication, practice-host
qualification and both metal entitlements passed without printing credential material.

Candidate-03 made 481 bounded OANDA candle requests: 479 succeeded and two initial attempts
returned HTTP 504 (one XAUUSD and one XAGUSD). Both recovered within the existing bounded retry
policy and did not produce a failed collection run or open gap. The run received and persisted 49
completed MBA candles per metal. No account-state, trade, order, position or transaction endpoint
was accessed.
