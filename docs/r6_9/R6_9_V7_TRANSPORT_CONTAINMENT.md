# Frozen V7 transport constraints

The R6.9 consent binding uses the existing V7 workload schema and unchanged frozen transport implementation. Scope remains verified HTTPS GET on OANDA practice for completed XAU_USD and XAG_USD M5 candles, count 48, MBA, smooth false. Thirty blocks alternate A/B, with 120 nominal GETs, 1,800 monotonic seconds and at most 480 conservatively charged attempts. Charge 481 remains refused before attempted transmission.

Retry policy remains one initial attempt plus three retries with 1/2/4-second backoff, circuit threshold five and reset 300 seconds. Uncertain writes are conservatively charged without replay or hidden retries. The deadline governs application admission and TLS write checks, without claiming physical network-egress exclusion. Existing deadline, journal and guarded shutdown fixtures run offline. USD expenditure and trading authority are zero. No R6.9 diagnostic has a provider connection path.
