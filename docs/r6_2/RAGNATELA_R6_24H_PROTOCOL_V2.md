# RAGNATELA R6 24-Hour Protocol V2

Protocol identity: `RAGNATELA_R6_24H_PROTOCOL_V2`

V2 preserves the V1 collection, timing, provider, API, resource, backup, safety and acceptance thresholds. It supersedes V1 only for lease ownership, write fencing, lifecycle evidence and authorization identity. The R6.1 partial experiment cannot be resumed or credited to a V2 run.

## Frozen workload

- Duration: 86,400 actual elapsed seconds; the original UTC deadline cannot move across restarts.
- Providers: `OANDA_PRACTICE_CANDLES`, `FEDERAL_RESERVE_BOARD_H10`, and `FEDERAL_RESERVE_BOARD_H15`.
- Series: completed XAUUSD M5, completed XAGUSD M5, H.10 broad nominal USD daily, H.15 US02Y daily, and H.15 US10Y daily.
- Poll/sample/checkpoint/reader/backup cadence: 60/30/300/300/21,600 seconds, plus final backup.
- Retry/circuit policy: three retries, one-second base delay, open after five failures, reset after 300 seconds.
- Lease heartbeat/stale boundary: configured 15/120 seconds.
- Queue/restart policy: capacity 10,000; at most three supervised task restarts, spaced two minutes apart, without deadline extension.
- Expenditure: USD 0. Trading authority: none. API: loopback, bearer-authenticated, GET-only.

## V2 ownership contract

SQLite is the authoritative single-host ownership primitive. Every acquisition creates a unique owner ID and token and advances a monotonic generation. Acquisition, renewal, release and stale takeover execute under `BEGIN IMMEDIATE`. PID is audit evidence and never authorization.

One bounded in-process supervisor renews ownership on monotonic cadence and persists UTC heartbeat provenance. It continues during provider calls and backoff. Its first failure latches an unsafe condition; the collector stops admitting work and cannot silently reacquire.

Every collector mutation begins `BEGIN IMMEDIATE`, verifies the active token, generation, lifecycle state and freshness in the same transaction, then mutates and commits. This fence covers observations, revisions, cursors, request records, gaps, Market Memory, relationships, graph records, prospective events/outcomes, service state, alerts and authoritative checkpoints. A former generation cannot write or release its successor.

The JSON lease file is a sanitized evidence mirror, not authority. Mirror replacement uses bounded retry for Windows open-handle contention. A modified or missing mirror cannot grant database write access.

## Lifecycle and recovery

Clean stop is `STARTING -> RUNNING -> STOP_REQUESTED -> FINAL_CHECKPOINT -> STOPPED`, followed by verified release. `STOPPED` must be written while the fence remains valid. Ownership loss must not overwrite a successor's state and must not fabricate clean shutdown. Abrupt death is reconciled from process, ownership, heartbeat and checkpoint evidence as `CRASHED`, `STALE` or `UNKNOWN`.

A stale takeover is permitted only through the atomic database transition and always creates a new generation. The old process remains fenced even if it resumes. Restore over an actively owned database and controlled-offline access to an actively owned database are prohibited.

## V2 preflight and authorization

A future 24-hour run requires `RAGNATELA_R6_OWNER_AUTHORIZATION_V2` binding a fresh run ID, exact R6.2 candidate SHA, this protocol, exact state-root and private-evidence-root identities, the frozen provider/series configuration, Windows Credential Manager source, supervision/recovery policy, 86,400 seconds, USD 0, and no trading authority. Decision and offset-aware approval timestamp must be supplied by the owner after review.

V1 receipts are invalid for V2. No R6.2 engineering test authorizes a 24-hour run, Task Scheduler, public exposure, paid access, broker mutation or production merge.

## Additional V2 acceptance gates

In addition to every unchanged V1 gate, V2 requires exactly one winner under independent-process contention, a live-owner test crossing the real 120-second boundary, persistence-boundary rejection of stale generations, rejection of old-owner release, safe renewal-failure shutdown, accurate clean/crash state, cursor/observation/graph integrity across takeover, and isolated backup/restore validation.
