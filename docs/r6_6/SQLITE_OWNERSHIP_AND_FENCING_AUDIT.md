# SQLite ownership and fencing audit

`CollectorOwnership.acquire` opens the resolved database in WAL mode with synchronous FULL and a bounded busy policy. It enters `BEGIN IMMEDIATE` before reading the single row and holds the write transaction through replacement and event-history insertion. Owner IDs and tokens are randomly generated UUID4 values. A fresh or future ACTIVE holder is refused. A known expired ACTIVE holder is replaced with a new ID, token and generation. Generation advances within one continuing database history. A restoring or replacing operation can lose that history.

`heartbeat` enters a write transaction, validates the existing ID, token, generation, state and UTC age, then advances the heartbeat. A backwards wall-clock step fails the fence. The supervisor schedules renewal against monotonic time and latches a renewal failure. The latch works with runner admission guards. A paused process can resume before a worker detects takeover, so checking the supervisor latch does not atomically revoke every filesystem operation or socket send.

`ObservatoryStore.transaction` obtains a write reservation with `BEGIN IMMEDIATE` and validates the fence in that transaction before normal collector changes. Observations, revisions, cursors, run records, heartbeats, graph, memory and other operational paths use it. A set of connections to the same database sees the same fence. An admitted transaction serializes a successor's acquisition until commit or rollback. Fence validation is at transaction entry and does not impose an atomic wall-clock cutoff at commit. Release compares the original token, ID and generation before changing the row and only removes its matching mirror. An old release is rejected.

| Mutation path | Observed coverage |
| --- | --- |
| Ordinary collector operational writes | Fence verified inside the write transaction. A stale write or heartbeat was rejected after takeover. |
| Fenced store construction | `initialize` executes DDL and commits the FTS metadata record before entering an operational transaction. A stale reopen produced a committed change. |
| Controlled offline writer | New open refuses an ACTIVE owner. A handle opened before acquisition successfully wrote afterward. |
| Backup and restore | Backup creates a separate target and checks source ownership in applicable write paths. Restore prechecks a target before a separate copy, integrity check and replacement. The previous generation counter can reappear after restore. |
| Lease mirror, stop flag and external evidence | The mirror is internal to normal lease transitions as best-effort evidence but its filesystem changes cannot roll back with SQLite. Other paths need their own resource authority. |

Frozen read-only preflight blocks unreadable and unknown authoritative state. Direct acquisition of the synthetic corrupt file failed with a SQLite database exception, but an unknown state with parseable timestamps was acquired. On Windows failed opens in the diagnostic left file handles alive until exception cleanup or process exit, so the review isolated the failing probes in children. No ownership was granted for the corrupt file.

Evidence applies to the tested Windows NTFS volume and SQLite build. A normal path resolution test and an NTFS hard-link identity test address distinct cases. Linked or substituted databases require resource guards that agree with SQLite's sidecar identity. [Ownership source](../../src/ragnatela/ownership.py) · [Storage source](../../src/ragnatela/observatory_storage.py) · [SQLite WAL](https://sqlite.org/wal.html) · [SQLite file integrity](https://sqlite.org/howtocorrupt.html)
