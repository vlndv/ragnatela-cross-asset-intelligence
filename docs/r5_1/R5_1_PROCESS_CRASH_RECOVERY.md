# R5.1 Process Crash Recovery

`PROCESS_CRASH_RECOVERY_PASS`.

The minute-120 target was verified by lease PID before forced termination. Recovery took
119.957342 seconds including stale-lease expiry. The replacement process received a new PID,
archived the stale lease and resumed authentic completed-candle collection.

Counts were append-only/non-decreasing, OANDA cursor position advanced, SQLite integrity remained
`ok`, and no committed record was lost. A `STALE` health sample was recorded during the outage. The
final graceful stop released the lease and left no collector process running.
