# RAGNATELA R5 Executive Report

R5 implemented a fixed-duration, explicitly authorized Windows endurance harness with monotonic
elapsed accounting, five-minute evidence checkpoints, provider/request and health ledgers, resource
and WAL sampling, zero-expenditure enforcement, and a distinct 24-hour approval gate. Operational
monitoring now classifies the required states and deduplicates local incidents. Successful provider
recovery closes its durable outage gap. Shutdown records `STOP_REQUESTED -> FINAL_CHECKPOINT ->
STOPPED`. The Task Scheduler generator remains preparation-only and requires a dedicated user SID.

The protected R4 state was preserved at 254 observations, 13 relationships, 13 graph edges, 22
successful requests, zero gaps/events, and SQLite `ok`. Its pre-test file SHA-256 was
`28f3a7788fcf8eec1594ccda27f88545b3c998a7cb18d8a22758e063cd605c8f`; the supported backup restored
254 observations with checksum
`2f832a2ba3d6881693bc123ac82fdc52924bb51ef56aa8770c9110c4e2ac0efb`.

No approved OANDA credential was available to the execution session. Therefore the frozen
five-source four-hour start gate was not met and the full test was not started. A separately
identified 180.000-second Federal Reserve segment made two successful zero-cost requests, accepted
54 authentic observations plus one derived spread, produced two provenance-linked relationships
and graph edges, and recorded zero failures, gaps, duplicates, or backlog. All 12 health samples
were `HEALTHY`. Classification: `FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL` and
`FOUR_HOUR_TEST_NOT_COMPLETED` for the frozen four-hour identity.

Separate synthetic engineering validation passed adapter outage/circuit recovery, forced-process
crash recovery, stale-lease recovery, cursor recovery, duplicate prevention, database integrity,
20 concurrent API reads, eight dashboard screen reads, graceful stop, and backup/restore snapshot
equivalence. These do not substitute for the missing live four-hour window.

Operational status: `WINDOWS_SERVICE_CONFIGURATION_REVIEW_PASS`,
`WINDOWS_SERVICE_ACCOUNT_NOT_PROVISIONED`, `TASK_SCHEDULER_INSTALLATION_NOT_AUTHORIZED`,
`TWENTY_FOUR_HOUR_SOAK_NOT_EXECUTED`, `NOT_24_7_SOAK_QUALIFIED`,
`RAGNATELA_RESEARCH_ONLY`, `NO_DEFENSIBLE_CANDIDATE`, and
`NOT_AUTHORIZED_FOR_BROKER_EXECUTION`.
