# Service State Transitions

Normal lifecycle:

`STARTING -> RUNNING -> STOP_REQUESTED -> FINAL_CHECKPOINT -> STOPPED -> RELEASED`

Ownership failure lifecycle:

`STARTING|RUNNING -> OWNERSHIP_LOST -> process exit`

Crash reconciliation may classify a non-running process with unreleased ownership as `CRASHED` while fresh or `STALE` after expiry. `UNKNOWN` is used when process, lease or heartbeat evidence conflicts. An abrupt termination never receives a manufactured `STOPPED` record.

Clean shutdown writes `STOPPED` while the token and generation still own the database, then releases ownership and verifies release. No post-release write is authoritative.
