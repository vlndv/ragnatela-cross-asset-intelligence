# R6.7 ownership and storage security

R6.7 implements the scoped resource design while retaining V7's mandatory discovery. Review the scoped Windows/SQLite trust boundary, targeted regression receipts and final classification before deciding on a new live protocol.

| Invariant | Enforcement and evidence |
| --- | --- |
| I1–I2 · exclusive collector and atomic acquisition | `ownership.py` uses one singleton guarded by `BEGIN IMMEDIATE`. Spawned independent same-database collectors race behind a barrier. |
| I3–I4 · authorized writes and bootstrap | `observatory_storage.py` keeps transaction-authorized persistence separate from public read-only query handles. Schema DDL and metadata commit under the same fence or offline check. |
| I5 · offline isolation | Independent process holds an existing offline handle while a collector acquires ownership. Its attempted write is refused. |
| I6–I7 · generation and restore | File identity, token and generation protect the old state. Backup capabilities are retired, and restore atomically publishes a new identity only. Snapshot corruption, interruption and stale-token validation are covered. |
| I8 · exclusive resources | Held evidence-file locks and exclusive WSGI socket binds reject collisions across database roots. The process-crash fixture confirms abandon/reacquire behavior. |
| I9 · safe shutdown | The V7 transport closure and STOPPED event recorder remains in the full suite. Evidence stays reserved through the final manifest. Old generations cannot release successor authority. |
| I10 · provider scope | The frozen endpoint, transport, journal and budget tests remain intact. All fixtures are offline or test loopback. |
| I11 · temporal integrity | Previous suites and numerical certification with unchanged fingerprints, plus synthetic contention and crash cursor integrity. |
| I12 · explicit uncertainty | Malformed or missing authority, inconsistent snapshot evidence, unsafe resource identity, unsupported synchronization and mandatory discovery ambiguity block their operations. |

See [writer matrix](OFFLINE_WRITER_FENCING.md), [restore](RESTORE_GENERATION_CONTINUITY.md), [resource scope](SCOPED_RESOURCE_OWNERSHIP.md), [regression](R6_7_REGRESSION_RESULTS.md) and [final qualification](R6_7_FINAL_ENGINEERING_QUALIFICATION.md).
