# Graceful Stop Validation

An empty synthetic collector acquired generation ownership, persisted `STARTING`/`RUNNING`, observed the owner stop marker, then persisted `STOP_REQUESTED`, `FINAL_CHECKPOINT` and `STOPPED` while its fence remained valid. It subsequently released ownership and removed only its own mirror.

Read-only status after exit reported durable state `STOPPED`, ownership state `RELEASED`, effective state `STOPPED`, no live worker and no lease mirror.

Result: `R6_2_GRACEFUL_STOP_PASS`.
