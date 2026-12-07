# R6.4 Connection Reuse Evidence

## Real connection proof

`test_real_https_requests_reuse_exactly_one_tls_connection` ran with 2 and 10 sequential HTTPS GETs. In each parameterization the server accepted exactly one TCP/TLS connection, the transport generation stayed 1, the first request recorded `connection_reused=false`, and every later request recorded `true`.

`test_oanda_gold_and_silver_share_connection_without_changing_candle_semantics` sent the existing XAUUSD and XAGUSD completed-candle request shapes over one accepted connection. Both records retained their distinct instruments, completed-candle flags and one request-chain identity.

This proves reuse at the server's accepted-socket boundary, not merely retention of a Python object.

## Interpretation

The evidence establishes fewer local connection establishments when a peer permits keep-alive. It does not establish a real OANDA reliability, latency or 504-rate improvement. Those remain live hypotheses requiring separate owner authorization.
