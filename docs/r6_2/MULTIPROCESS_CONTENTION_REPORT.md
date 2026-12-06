# Multiprocess Contention Report

Windows `spawn` processes were released through a shared event against the same new database and lease mirror. Exactly one process acquired generation 1; the other received `ActiveOwnershipError`. Both processes exited normally and final SQLite integrity was `ok`.

Python 3.14 initially exposed a WAL-bootstrap lock before the authoritative transaction. R6.2 added bounded retry around WAL/schema bootstrap. The contention test then passed five consecutive Python 3.14 repetitions and both complete regression suites. No test relied on random sleep to release the acquisition race.

Result: `R6_2_ATOMIC_OWNERSHIP_PASS`.
