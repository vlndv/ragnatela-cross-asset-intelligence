# V7 durable transmission state machine

The append-only JSON-lines journal uses schema
RAGNATELA_R6_5_5_GET_WRITE_JOURNAL_V2. Its header binds receipt digest and
original monotonic cutoff. Each reservation identifies the sequence, policy,
allow-listed route and frozen attempt number. There is one final disposition
per reservation.

| Durable record | Meaning | Charge |
|---|---|---:|
| RESERVED without a terminal | Durable reservation was made before socket work. A crash leaves no proof a write was absent. | 1 |
| NOT_SENT | No call entered the guarded TLS write. The reservation was definitively rejected before transmission. | 0 |
| WRITTEN | All request bytes were accepted by the local TLS API and its final clock/stop check passed. The record is synced before response processing. | 1 |
| TRANSMISSION_UNCERTAIN | A write entered but its complete in-window status cannot be established. Byte and invocation counts plus safe reason classes are retained. | 1 |

There is no redundant durable WRITE_STARTED record. The synced reservation
already covers the crash window, including a crash between local completion and
the terminal fsync. There is no durable response alias for WRITTEN. HTTP
status, parse results and provider diagnostics belong to the separate SQLite
request ledger. They cannot reverse a charge. WRITTEN does not imply OANDA
received the request or that a packet left the host before cutoff.

An unresolved reservation or uncertain terminal blocks further V7 admissions,
including on restart. Known, determinate response failures can follow the
frozen collection retry policy within the same window. If terminal fsync
fails the request is not handed to response processing and the failed journal
cannot be used to admit more work.
