# Atomic Ownership Design

R6.2 makes SQLite the authoritative single-host synchronization primitive. A singleton ownership row contains an immutable random owner token, monotonically increasing generation, PID, acquisition time, last heartbeat, stale threshold and lifecycle state. A history table records every acquisition, release, loss and takeover.

Acquisition uses `BEGIN IMMEDIATE`, reads the current row, rejects a fresh `ACTIVE` owner, and atomically advances the generation when ownership is free or stale. Renewal and release use the same transaction and compare both token and generation. PID is deliberately excluded from authorization because Windows may reuse it.

The JSON lease file is a sanitized, atomic mirror used for operator evidence and compatibility. It is written or removed while the authoritative database transaction is held, and every cleanup operation compares token and generation. It cannot grant write authority and a stale process cannot remove a successor's mirror.

This design avoids POSIX-only locking assumptions. SQLite WAL and `BEGIN IMMEDIATE` provide the Windows-tested cross-process serialization required by the active database, while generation fencing prevents a paused former process from resuming writes after takeover.
