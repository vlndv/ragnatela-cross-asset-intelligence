# V7 transport preservation

The review changes no implementation or inputs to the deadline and budget tests. Frozen V7 retains OANDA practice HTTPS GET only, XAU_USD and XAG_USD completed M5, count 48, MBA price, smooth false, alternating A/B ordering across 30 sequential blocks, 120 scheduled GETs, and 1,800 monotonic seconds. Per-request and experimental persistent HTTPS retain certificate and hostname verification.

The ceiling remains 480 conservatively charged attempts, with charge 481 rejected before transport, one initial attempt plus three retries, backoff 1/2/4 seconds, circuit threshold five and reset 300 seconds. An unresolved transmission is charged and never replayed. The deadline is an application-level bound, without a physical network-egress guarantee. V7 localhost TLS, uncertain-write, shutdown and same-run recovery were tested. USD expenditure and trading authority remained zero.
