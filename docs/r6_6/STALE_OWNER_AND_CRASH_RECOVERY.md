# Stale owner and crash recovery

The active row is authoritative for database takeover. The controls compare token, owner ID, generation, state and UTC heartbeat age. The process creation timestamp can reveal possible PID reuse in diagnostics. PID reuse does not grant authority to an old token. A future heartbeat or failed fence blocks the active operation. A renewal worker latches failures, and acquisition does not wait for after-the-fact process classification to grant a generation.

The independent crash fixture preserved the committed cursor, rolled back an uncommitted change and transferred generation 1 to generation 2. The paused fixture confirmed rejection of old operational writes, heartbeats and successor release. It also confirmed a stale schema initialization write, which blocks any universal no-post-loss-writes claim.

A graceful V7 run commits STOPPED while it owns the fence after transport closure. An abrupt crash retains incomplete evidence. Recovery requires the same receipt, run, original monotonic window on the same boot, durable checkpoint, and consistent anchored journal. Durable STOPPED and unresolved transmission prevent replay. Independent incident files may describe loss without claiming a successor's lifecycle record.

Backup and restore are outside this continuity guarantee. An isolated restore reproduced a repeated numeric generation after replacement of the file with a previously released snapshot. Distinct tokens still fenced the two owners within the final database. Maintenance must participate in the same reservation regime before using generation continuity as a global invariant.
