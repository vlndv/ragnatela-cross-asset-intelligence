# R6.2 Final Engineering Validation

Final engineering classification: `R6_2_LEASE_SAFETY_ENGINEERING_PASS`.

| Gate | Evidence-supported result |
|---|---|
| Original defect | Reproduced from preserved run and source; two sustained runners omitted renewal |
| Atomic ownership | PASS; exactly one independent-process winner; generation monotonic |
| Real 120-second owner | PASS; 121.609151 measured seconds, contender rejected, owner write succeeded |
| Write fencing | PASS for observation, cursor, graph, service and shared transaction boundary |
| Old-owner release | Rejected without changing successor mirror |
| Heartbeat failure | Latched unsafe; no silent reacquire |
| Graceful stop | `STOPPED` persisted before `RELEASED` |
| Crash recovery | Uncommitted write rolled back; `CRASHED`; generation-2 recovery |
| SQLite/backup/restore | integrity `ok`; isolated restore and snapshots preserved |
| API/terminal | authenticated read-only API and all eight screens preserved |
| Python 3.11.16 | 291 passed, 1 separated real-time test skipped; 45.21s |
| Python 3.14.9 | 291 passed, 1 separated real-time test skipped; 45.09s |
| Numerical fingerprints | 74/74 on 3.11; 74/74 on 3.14 |
| Real-time test | separately executed and passed in 122.27s |
| Ruff | check PASS and format-check PASS on changed paths |
| Compileall | PASS |
| Wheel/sdist/Twine/import | PASS |
| Dependency audit | no known vulnerabilities |
| Bandit | zero high-severity findings; medium dynamic-SQL reports reviewed as fixed fragments/bound parameters |
| Secret scan | zero staged findings |
| Broker/paid activity | none; expenditure USD 0 |
| New 24-hour run | not started |

The deliberate default skip prevents every ordinary regression run from spending two real minutes; the exact same test was separately enabled with `RAGNATELA_R6_2_REALTIME_STALE_TEST=1` and passed. It is not counted inside either 291-test regression result.

Engineering code candidate: `a7e6d76946d179de5964023fa183cf587fc66406`. Documentation may advance the research branch HEAD without changing this immutable executable identity.
