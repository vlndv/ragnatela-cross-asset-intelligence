# Stale Owner Write Rejection

A generation-1 writer persisted one synthetic observation and cursor. After controlled expiry, generation 2 acquired atomically. Generation 1 was then rejected when attempting an observation insert, cursor advance, graph-node append and misleading `RUNNING` service heartbeat. Its release returned false and did not alter generation 2's lease mirror.

A separate live-but-stale process test advanced to generation 2 while the old PID still existed. The resumed old process received `OwnershipLostError`, could not write its cursor, and could not release its successor. Final integrity was `ok`.

Result: `R6_2_WRITE_FENCING_PASS`.
