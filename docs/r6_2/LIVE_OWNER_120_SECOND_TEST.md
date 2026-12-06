# Live Owner 120-Second Test

Evidence schema: `RAGNATELA_R6_2_LIVE_OWNER_120_SECOND_TEST_V1`

| Field | Result |
|---|---|
| Start UTC | `2026-12-06T10:30:02.418804Z` |
| Finish UTC | `2026-12-06T10:32:04.027955Z` |
| Actual measured interval | `121.609151` seconds |
| Actual stale threshold | `120` seconds |
| Owner PID | `17140` |
| Owner generation | `1` |
| Contender PID | `24016` |
| Contender result | `REJECTED` |
| Post-boundary owner write | `WRITE_OK` |
| SQLite integrity | `ok` |
| Pytest result | `1 passed in 122.27s` |

Collector A ran in an independent Windows process with a five-second supervisor heartbeat. After the real stale boundary, independent collector B attempted the same database and was rejected. A then persisted a fenced cursor and released cleanly. Synthetic fixtures only; provider credentials, broker endpoints and R6.1 state were not accessed.

A first equivalent run also passed in 122.24 seconds but lacked the exact timestamp printout; it is supporting evidence only and was not combined with this recorded qualification.
