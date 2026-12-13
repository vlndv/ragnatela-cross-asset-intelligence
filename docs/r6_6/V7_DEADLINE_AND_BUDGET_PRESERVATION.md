# V7 deadline and request budget

The reviewed branch changes only documentation and a standalone synthetic validation fixture. The frozen 30 sequential 60-second blocks alternate A→B and B→A with 120 scheduled GETs. Transport A is `PER_REQUEST`, B is `PERSISTENT_EXPERIMENTAL`. Collection uses one immutable 1,800-second monotonic window and charges up to 480 GET attempts. A charge that would exceed 480 is rejected before transport. This is an application-level admission and attempted-write contract. It cannot establish an atomic physical network-egress boundary.

Both policies preserve verified TLS, OANDA practice only, XAU_USD and XAG_USD completed M5, count 48, MBA price, and smooth false. Retry policy remains four attempts maximum with 1/2/4-second backoff, circuit threshold five exhausted cycles, reset 300 seconds, USD 0 and no trading authority.

The frozen matrix exercised TCP/TLS setup and reservation crossing cutoff, connection reuse and recreation, retries, nonblocking partial writes and uncertainty. A definite pre-write rejection costs no transmitted attempt. A completed or uncertain write is charged conservatively. An unresolved durable journal charge blocks replay and carries through recovery. Tests exercised charge 480 and refusal of 481, no hidden retries, graceful transport closure, fenced STOPPED and ownership loss. No live provider was contacted.
