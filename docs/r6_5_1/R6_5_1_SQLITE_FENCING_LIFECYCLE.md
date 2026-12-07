# SQLite Fencing and Lifecycle Tests

The runner uses `CollectorOwnership` and `ObservatoryStore.open_collector` with the acquired generation fence. Existing regressions preserve stale-generation rejection, single-writer ordering, idempotent observations, cursor-after-commit semantics, Market Memory and temporal graph integrity.

The end-to-end runner fixture persisted `STOPPED`, returned SQLite integrity `ok`, changed authoritative ownership to `RELEASED`, and removed the matching lease mirror. A competing process, non-fresh root or active ownership blocks before credential access.

