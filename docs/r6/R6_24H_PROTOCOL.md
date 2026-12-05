# R6 24-Hour Endurance Protocol

Protocol: `RAGNATELA_R6_24H_PROTOCOL_V1`. Frozen engineering candidate:
`b746a1cefb8c7bf893dddfd9caf201f3a7bba850`. Protocol changes require a new protocol version and a
new owner receipt; thresholds must not be changed after a run begins.

## Identity and authorization

- One unique run ID and a private `RAGNATELA_R6_OWNER_AUTHORIZATION_V1` receipt.
- Receipt-bound candidate commit, five-source registry, state-root SHA-256 identity, Windows
  execution environment, Credential Manager source, supervision/stop policy, recovery policy,
  data scope, zero expenditure, and no trading authority.
- Credential target: `RAGNATELA/OANDA/PRACTICE`; secret bytes never enter arguments, XML, SQLite,
  logs, checkpoints, or public evidence.
- Maximum and required PASS duration: exactly 86,400 actual elapsed seconds. Prior R5.1 time and
  separate attempts cannot be combined.

## Frozen configuration

- Providers: OANDA practice completed XAUUSD M5 and XAGUSD M5; Federal Reserve H.10 broad nominal
  USD daily series; Federal Reserve H.15 US02Y and US10Y daily series.
- Derived records: gold/silver ratio and 10Y-2Y spread only.
- Poll 60 seconds; resource/health sample 30 seconds; durable checkpoint 300 seconds; authenticated
  API plus all-eight-screen terminal probe 300 seconds; consistent backup/restore every 21,600
  seconds and at final stop.
- Collector retry count 3, base delay 1 second, circuit opens after 5 failures, resets after 300
  seconds, lease stale boundary 120 seconds, queue limit 10,000.

## Acceptance gates

- Full authorized duration reached without deadline extension; collector uptime, healthy uptime,
  planned/unplanned interruption, market closure, and source-unavailability time reported
  separately. Disconnected time is never healthy time.
- Exact three-provider registry and five-source semantics preserved. Daily no-change responses and
  documented market closure are not failures. No unexplained open gap may remain.
- SQLite integrity `ok`; no persisted duplicate; cursor non-regression; append-only observations,
  revisions, relationships, graph edges, events, and outcomes; deterministic historical snapshot
  reproduction; backup/restore counts, cursors, graph, events, and fingerprint equal.
- API is loopback-only, bearer-authenticated, GET-only: protected GET=200, missing token=401,
  POST=405. Success 100%; P95 latency <=250 ms and maximum <=1,000 ms. P99 is reported only for at
  least 100 samples.
- Terminal produces all eight screens through read-only connections and does not alter the active
  lease or stop the collector.
- Peak working set <=268,435,456 bytes; WAL <=134,217,728 bytes; database growth <=1,073,741,824
  bytes; queue backlog below configured capacity; free disk never below 1,073,741,824 bytes.
- Zero expenditure; no account/order/trade/position endpoint; no public listener; no paid service.

Any missing authorization, incomplete duration, threshold breach, integrity failure, unexplained
gap, credential failure, secret disclosure, execution-route observation, or deadline extension
precludes `R6_24H_ENDURANCE_PASS`.

## Recovery and stopping

The harness checkpoints the original UTC start/deadline, elapsed time, collector uptime, initial
counts, run identity, and configuration fingerprint. `--resume` must match the checkpoint and never
moves the original deadline. The stop marker is the emergency-stop mechanism. Task restart is
bounded to three attempts at two-minute intervals. There is no infinite restart loop.

The collector closes gracefully, emits final evidence, validates an isolated backup restore, stops
the loopback API, and releases its lease. Owner-controlled reboot/logout/sleep testing is outside
this run unless separately authorized.
