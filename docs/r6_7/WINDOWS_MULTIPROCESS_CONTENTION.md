# Independent Windows-process qualification

The exact archived tree ran 45 cases per interpreter under the ordinary non-elevated Windows token in session 1. All databases, paths and listeners were synthetic. Other independent Windows cases ran in the full regression. Process IDs below belong to the fixtures. The raw test evidence is kept outside tracked files.

| Scenario | CPython 3.11.16 | CPython 3.14.9 |
| --- | --- | --- |
| Same state, different run and lexical alias | PID 23972 committed generation 1. PID 31212 received active-ownership rejection. | PID 22048 committed generation 1. PID 16964 was rejected. |
| Two databases sharing an evidence root | PID 28632 won the evidence scope. PID 19648 was rejected despite using a separate database. | PID 31072 won. PID 29544 was rejected. |
| Pre-existing independent offline writer | PID 16452 was rejected while PID 14396 held generation 1. | PID 16652 was rejected while PID 17652 held generation 1. |
| Reservation interrupted by child exit | PID 5952 exited with code 83. The successor obtained the lock. The earlier scope's repeated cleanup had no effect. | PID 3780 exited with code 83 with the same recovery disposition. |
| Distinct databases sharing one loopback listener | PID 31860 received Windows error 10048 while PID 14396 held the port. The partial evidence guard was reacquired after the bind error. | PID 31544 received error 10048 while PID 17652 held the port. Partial rollback also succeeded. |
| Native resource denial without ACL changes | PID 31896 received native errno 13 from a synthetic guard path owned as a directory. No evidence root was created. | PID 14212 received native errno 13 with the same result. |
| Restore interrupted before publication | PID 17584 exited at the publish barrier. No visible database appeared until a validated retry. | PID 5488 produced the same disposition. |
| Explicit real-time lease test | PID 2312 retained generation 1 after 122.037473 s. Contender PID 19288 was rejected. Integrity and post-boundary write passed. | PID 4516 retained generation 1 after 122.10533 s. Contender PID 15560 was rejected. Integrity and post-boundary write passed. |

The database fixtures retain one committed cursor, reject stale owner writes and successor release, and roll back a killed child's uncommitted transaction. The V7 integration fixtures reject evidence contention and a restored state before synthetic credential loading. The clock, ambiguity, journal, TLS deadline, uncertain transmission and STOPPED cases are covered by the exact-tree suites.
