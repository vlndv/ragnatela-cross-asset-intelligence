# Connection and Retry Fault-Injection Evidence

The combined R6.4, R6.5 and R6.5.1 focused set passed 83 tests. It covers HTTP 200, 429, 500, 502, 503 and 504; real local TLS reuse; server close; idle close; reset; partial response; invalid framing; recreation; attempt diagnostics; exact 1/2/4 retry delays; four-attempt exhaustion; five exhausted cycles; circuit reset; and recovery.

The runner wraps, rather than replaces, those qualified transports and collector retry logic. Every GET passes through the durable budget. HTTP failures remain provider-request ledger failures; later recovery cannot rewrite the failed collection.

These are offline fault results. They are not evidence that persistent HTTPS reduces live HTTP 504 frequency.

