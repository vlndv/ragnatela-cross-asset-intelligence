# Crash Recovery Validation

An independent owner was killed inside an open `BEGIN IMMEDIATE` transaction after inserting an uncommitted collection-run row. Windows process evidence classified the owner as `CRASHED`; the row was absent after termination and SQLite integrity was `ok`. After the configured controlled stale interval, recovery acquired generation 2 and persisted a new cursor.

No `STOPPED` state was fabricated for the killed process. Recovery depended on process absence, stale ownership, transaction rollback and a new token/generation—not PID identity or deletion of ambiguous evidence.

Result: `R6_2_CRASH_RECOVERY_PASS`.
