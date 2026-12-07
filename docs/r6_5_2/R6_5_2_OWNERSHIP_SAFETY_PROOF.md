# R6.5.2 Ownership-Safety Proof

Process classification is an early conflict gate, not the write-authorization primitive.
SQLite generation ownership remains authoritative.

1. A fresh `ACTIVE` row whose heartbeat age is below `stale_seconds` produces
   `SAME_ROOT_ACTIVE_OWNER` and blocks preflight.
2. Unknown states, unreadable databases, future heartbeats and invalid timestamps produce
   `AMBIGUOUS_PROCESS` and block.
3. An expired generation is identified as `STALE_PROCESS_RECORD`; PID reuse is detected when
   the observed process creation time is later than the generation acquisition time.
4. Even after process preflight, `CollectorOwnership.acquire()` serializes contenders with
   SQLite `BEGIN IMMEDIATE`. The simultaneous-start test produced exactly one `ACQUIRED` and
   one `BLOCKED` result.
5. Every collector mutation still verifies owner token and generation in the same transaction.
   No ownership, heartbeat, retry, circuit, or store code was weakened.

Released generations do not block. A live same-root command still blocks even if its SQLite
generation is stale or absent, closing the startup interval before ownership publication.
