# R6.2 Lease Safety Invariants

Status: frozen before implementation. These invariants apply to every collector entry point that can mutate an observatory database.

1. **Exclusive owner.** At most one `(owner_token, generation)` pair is authorized to mutate one observatory database at a time.
2. **Fresh ownership.** The owner renews its database lease at the configured heartbeat cadence. A lease whose heartbeat reaches the stale threshold is not write-authorized.
3. **No stale-owner writes.** Every collector mutation verifies the active token, generation, state and freshness inside the same SQLite `BEGIN IMMEDIATE` transaction as the mutation.
4. **Atomic takeover.** Acquisition, renewal, release and stale takeover serialize through SQLite's single-writer lock. Exactly one contender can advance the generation.
5. **Safe recovery.** A stale generation may be replaced only by an atomic transaction that records the predecessor and creates a new token and generation. PID is evidence, not authority.
6. **Durable state.** Clean shutdown persists `STOP_REQUESTED`, `FINAL_CHECKPOINT`, then `STOPPED` before release. Ownership loss never writes `STOPPED` over a successor. Abrupt death is reconciled as `CRASHED` or `STALE`, not fabricated as a clean stop.
7. **Single writer.** A collector uses `COLLECTOR_FENCED_WRITER`; read-only clients use `READ_ONLY_READER`; controlled offline writers are rejected while the target database has active ownership.
8. **No false success.** A lease file, PID, database state string, or heartbeat alone is insufficient evidence of a live collector. Health reconciliation considers the ownership row, heartbeat age, process evidence and completed checkpoints.

Acceptance requires automated tests for every invariant, independent-process contention, and one real-time live-owner test crossing the configured 120-second stale boundary.
