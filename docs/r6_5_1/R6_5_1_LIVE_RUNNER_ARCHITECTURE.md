# Live Runner Architecture

The CLI delegates to `run_live_ab` in `src/ragnatela/r6_5_1_runner.py`. The execution order is fixed:

1. Parse a private receipt and verify every bound field.
2. Verify candidate commit/tree and reject executable worktree changes.
3. Verify Windows Time, root freshness, process conflicts, route and budget constants.
4. Persist private preflight and receipt evidence.
5. Retrieve only the approved Windows Credential Manager secret.
6. Acquire SQLite generation ownership and start bounded heartbeat supervision.
7. Execute the frozen sequential crossover with a shared durable GET budget.
8. Persist arm checkpoints before and after collection.
9. Persist `STOP_REQUESTED`, `FINAL_CHECKPOINT` and `STOPPED`.
10. Close both transports, release ownership, verify SQLite, and hash final evidence.

The runner reuses the existing `CollectorService`, `OandaPracticeCandlesProvider`, `BudgetedABTransport`, persistent/per-request transports, `CollectorOwnership`, `OwnershipSupervisor`, and fenced `ObservatoryStore`. It introduces no background network worker and no transport-level replay.

