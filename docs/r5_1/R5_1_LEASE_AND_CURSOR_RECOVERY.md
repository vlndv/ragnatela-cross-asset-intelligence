# R5.1 Lease and Cursor Recovery

`LEASE_RECOVERY_PASS`; `CURSOR_RECOVERY_PASS`.

At minute 120 the supervisor verified the collector PID against the active lease before forced
termination. An immediate lease acquisition was rejected. After the frozen 120-second stale period,
the stale lease was archived and exactly one replacement collector started.

Append-only table counts did not decrease, all provider cursors remained present, cursor update
times did not regress and the OANDA position advanced from the pre-crash M5 interval to the first
post-restart completed interval. SQLite was `ok` on both sides. No lease was manually deleted.
