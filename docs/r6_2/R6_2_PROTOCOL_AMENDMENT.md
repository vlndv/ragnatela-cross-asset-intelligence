# R6.2 Protocol Amendment

V1 is preserved unchanged in `docs/r6/R6_24H_PROTOCOL.md`. R6.1 demonstrated that `run_r6_qualification()` acquired `ProcessLease` but never called `heartbeat()`. The older bounded endurance runner had the same omission. The ordinary collector renewed only after returning from collection, leaving blocking operations outside a guaranteed renewal path. The V1 file update itself performed read/check/temp-replace without an atomic ownership guard.

V2 replaces file authority with SQLite generation ownership and transaction-level fencing. It adds an independent bounded heartbeat supervisor, explicit ownership-loss policy, clean `STOPPED`-before-release ordering, crash reconciliation, active-database offline/restore blocking, and real multiprocess acceptance tests.

Collection semantics, five-series meaning, provider identities, numerical calculations, Market Memory causality, Temporal Knowledge Graph history, API/terminal read-only behavior, resource ceilings and zero-expenditure/trading prohibitions are unchanged.

The R6.1 run `R6-1-24H-20261205-A` remains `R6_24H_ENDURANCE_PARTIAL`. It cannot be resumed, extended, combined with a smoke, or authorized by amendment. Any V2 endurance attempt needs a new candidate, state root, private evidence root, run ID and owner receipt.
