# OANDA Read-Only Endpoint Audit

Static and intercepted tests enforce HTTPS via Python's verified default TLS context, host
`api-fxpractice.oanda.com`, ten-second timeout, 2,000,000-byte response cap, GET only, and only:

- `/v3/instruments/XAU_USD/candles`
- `/v3/instruments/XAG_USD/candles`

Queries are bounded (`count=3` for provider-check; maximum 500), `granularity=M5`,
`price=MBA` and `smooth=false`. Redirects, non-allow-listed paths, oversized responses and HTTP
errors fail closed. The module contains no generic method selector and no account/order/trade/
position/transaction path. Cost is declared USD 0.

Candidate-03 transmitted only these qualified endpoints. The request ledger contains 481 OANDA
requests, no non-GET method, no URL credential and no account/order/trade/position/transaction path.
