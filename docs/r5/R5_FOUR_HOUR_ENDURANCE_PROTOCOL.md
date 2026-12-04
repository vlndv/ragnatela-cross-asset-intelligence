# R5 Four-Hour Endurance Protocol

Status: `FROZEN_BEFORE_LIVE_EXECUTION`

## Identity and immutable boundary

- Test identity: `R5-20261204-FOUR-HOUR-01`.
- Parent commit: `3f53b567c6019104c4f04a4197ba4a5cb2acdff5`.
- Parent tree: `08a7f6ed64f0a19502a58805fe6c592b6cfbe631`.
- Branch: `research/r5-windows-endurance-qualification`.
- Planned duration: exactly 14,400 monotonic seconds.
- Maximum authorization: one four-hour supervised window.
- State: a new isolated R5 state copied by SQLite backup from the protected R4 state.
- Evidence: a private absolute directory outside Git; only sanitized metrics may enter `docs/r5`.
- Expenditure ceiling: USD 0.
- Trading authorization: none.

The software commit and sanitized configuration fingerprints must be recorded immediately before
the run. A dirty-tree fingerprint is not an acceptable substitute for a committed source identity.
The original numerical modules and R3-R10/R12 thresholds are outside the operational change boundary.

## Provider configuration and cadence

The required adapters are exactly:

1. `OANDA_PRACTICE_CANDLES`: XAUUSD and XAGUSD, completed M5 candles, MBA payload, minimum
   collection interval 60 seconds.
2. `FEDERAL_RESERVE_BOARD_H10`: broad nominal dollar index, local check interval 21,600 seconds.
3. `FEDERAL_RESERVE_BOARD_H15`: US02Y and US10Y, local check interval 21,600 seconds.

Derived records are limited to the gold/silver ratio and 10Y-minus-2Y spread. No additional source,
instrument, backfill range, account endpoint, streaming route, or order route is permitted.
The collector poll is 60 seconds, health/resource sampling 30 seconds, and durable evidence
checkpointing 300 seconds.

## Start and stop criteria

Start only when all of the following are true:

- the committed R5 source identity is recorded;
- the protected R4 source database has an integrity-checked, fingerprinted backup;
- the isolated database passes `PRAGMA integrity_check`;
- all three required adapters are configured, including an approved OANDA practice credential;
- the system clock, disk free space, Python executable, working directory, state root, and evidence
  root are recorded without secrets;
- the execution ledger is empty for this test identity;
- no collector lease is active.

The deadline is `start_monotonic + 14,400`. Finish is the first monotonic instant at or after that
deadline, unless an administrative/safety stop occurs. The final sequence is
`STOP_REQUESTED -> FINAL_CHECKPOINT -> STOPPED`. The wall-clock UTC timestamps and monotonic elapsed
time are both evidence. A partial run cannot be joined to another run and called four hours.

Administrative stop conditions are: expenditure above zero; state-root ambiguity; credential
exposure; database integrity failure; disk free space below 1 GiB; queue at its configured limit;
unverified process identity; non-loopback API binding; any broker mutation path; or loss of
supervision.

## Frozen failure schedule

- Minute 60: adapter-level network failure for OANDA, lasting five collector polls. Do not disable
  global Windows networking. Require recorded failures, unavailable/degraded health, bounded retry,
  circuit behavior when threshold is reached, no fabricated observation, and recovery.
- Minute 120: record the dedicated collector PID, lease token hash, heartbeat, cursor set, database
  counts, and integrity result; force-terminate only that verified collector.
- Wait for the configured 120-second stale interval. An immediate restart must be rejected. Do not
  delete the lease.
- Restart once within the same supervised test window. Require stale-lease archival, cursor
  continuity, duplicate rejection, database integrity, and a visible recovery segment.
- Minute 180: create a supported SQLite online backup and restore it to an isolated directory.
- Throughout: one read-only API reader, the eight-screen read-only terminal, and bounded historical
  queries operate concurrently. Closing the terminal must not stop collection.

If an implementation defect is corrected, this test identity fails and a new identity is required.

## Frozen health and data-quality thresholds

- Required configured providers: 3/3.
- Required elapsed duration for PASS: at least 14,400 monotonic seconds.
- Expenditure: exactly USD 0.
- SQLite integrity: `ok` at every scheduled check.
- Unexplained database lock errors: 0.
- Queue backlog: less than the configured 10,000 limit; maximum must be reported.
- Duplicate persistence: 0. Replayed identities must be counted as rejected duplicates.
- Cursor regression: 0.
- Backdated records: 0; receipt and first-available times must retain causal ordering.
- Missing intervals: every interval must be either present or explicitly classified as provider
  outage, market closure, delayed official source, or retrospective recovery.
- API: 100% of scheduled authenticated reads return a valid read-only response; non-GET remains 405.
- API binding: loopback only.
- Backup and restore: integrity `ok`, counts/cursors/snapshot fingerprints equal at the checkpoint.
- Credentials and raw restricted payloads in evidence/publication: 0.
- Provider retry count: bounded by configured attempts; no unbounded process restart loop.
- Alerts: one open incident per type/scope; repeated samples must not create an alert storm.

Resource statistics (memory, CPU seconds, database/WAL bytes, disk growth, queue, processing and API
latency) must report median, nearest-rank P95, and maximum when at least two samples exist. No fixed
memory ceiling is introduced in R5; stability is judged from the complete profile and any trend is
reported rather than tuned after observation.

## Recovery success conditions

Network, process, lease, cursor, database, and backup recovery are classified independently. A
recovery PASS requires direct evidence for that mechanism. Existing observations, relationships,
graph edges, events, outcomes, revision lineage, known-at queries, and pre-failure snapshot
fingerprints must remain reproducible. New graph edges require real synchronized samples and full
provenance. Synthetic fixtures are permitted only in separately labelled engineering validation.

## Endurance classification

`FOUR_HOUR_SUPERVISED_ENDURANCE_PASS` requires the full duration, all three configured providers,
the frozen thresholds, and complete evidence. Otherwise use
`FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL`, `FOUR_HOUR_SUPERVISED_ENDURANCE_FAIL`, or
`FOUR_HOUR_TEST_NOT_COMPLETED` according to actual execution. Missing credentials or an execution
session that cannot safely remain supervised is not a PASS.

## Final evidence

The required private evidence is the execution ledger, source coverage, resource profile, health
timeline, provider request ledger, interruption/crash timeline, before/after database comparisons,
backup checksum/restore comparison, API latency samples, terminal-reader results, system identity,
and exact start/finish timestamps. Public reports contain only sanitized counts, timings,
fingerprints, methodology, and classifications; never tokens, raw provider payloads, live databases,
licensed market observations, Windows account details, or private paths beyond generic examples.
