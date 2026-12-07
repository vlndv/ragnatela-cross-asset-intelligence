# R6.5 A/B Scheduling Protocol

Maximum duration: 1,800 seconds. Nominal block interval: 60 seconds. Blocks: 30. Arm executions: 60.

| Block parity | Position 1 | Position 2 |
|---|---|---|
| Odd | `PER_REQUEST` | `PERSISTENT_EXPERIMENTAL` |
| Even | `PERSISTENT_EXPERIMENTAL` | `PER_REQUEST` |

Offsets are 0, 60, ..., 1,740 seconds from immutable start. Position 2 starts only after position 1 completes or is classified. The next block never overlaps unfinished work. If a block is late, it is recorded late or missing; it is not backfilled after the deadline.

The coordinator checks the monotonic schedule and UTC deadline. Windows Time preflight requires synchronized status and absolute offset no greater than two seconds. Wall-clock changes cannot extend the deadline recorded in the checkpoint.

Every collection cycle uses the frozen collector retry loop. A circuit-open result is a cycle result, not a hidden reschedule. Stops include authorization/candidate/protocol/root mismatch, budget refusal, ownership loss, evidence persistence failure, unsafe clock, credential rejection, forbidden endpoint, deadline and explicit owner stop.
