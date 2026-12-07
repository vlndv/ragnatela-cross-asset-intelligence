# R6.4 HTTP Connection Lifecycle

| State | Meaning | Allowed transition |
|---|---|---|
| `NEW` | No connection established | `CONNECTING`, `CLOSED` |
| `CONNECTING` | TLS/TCP establishment in progress | `READY`, `RECREATE_REQUIRED` |
| `READY` | Idle, owned, eligible for reuse | `IN_REQUEST`, `CLOSED` |
| `IN_REQUEST` | One serialized request/response | `READY`, `RECREATE_REQUIRED`, then `CLOSED` after a waiting close |
| `RECREATE_REQUIRED` | No reusable connection retained | `CONNECTING`, `CLOSED` |
| `CLOSED` | Terminal transport state | none |

The lock covers only connection establishment, one request/response exchange, invalidation, and close. It does not cover database writes or unrelated provider work. There is no pool and no worker thread.

Generation starts at zero and increments only after a new underlying connection successfully completes `connect()`. Reusing a connection leaves generation stable. A failed establishment does not increment it. Invalidating a connection does not itself create a new one.

Close is idempotent. If close races an active request, it waits for the serialized bounded socket operation, closes the retained connection, enters `CLOSED`, and causes queued or future calls to fail before a GET is sent.
