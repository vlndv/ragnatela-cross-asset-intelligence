# OANDA Transport Client Audit

| Area | Finding | Assessment |
|---|---|---|
| Pooling/reuse | New `HTTPSConnection` and TLS context per request; always closed | Remediation candidate; OANDA recommends persistence |
| Connect/read timeout | One combined 10-second timeout | Bounded, but phases are not separately observable |
| Scheduling | Providers sequential; OANDA instruments sequential XAU then XAG | Deterministic and low-rate; one slow call delays the cycle |
| Retry timing | Four attempts total with 1/2/4-second sleeps | Matches frozen R6.2 policy |
| Retry unit | Entire provider collection is retried | Can repeat an already-successful first instrument |
| Exhaustion | One `FAILED` collection and one open gap after attempt 3 | Correct frozen behaviour |
| Circuit | Counts exhausted collection cycles, not HTTP attempts | Correct; five failures required |
| Session recreation | Every request recreates the session | Avoids stale sockets but increases handshakes |
| Recovery | Next `AVAILABLE` collection closes all provider gaps | Both authentic gaps closed |
| Deduplication | Deterministic record identity plus SQLite primary key | Fixture tests prevent duplicates after replay |
| Candle completion | OANDA `complete` must be true; future timestamps rejected | Strong explicit semantics |
| Pagination | Fixed latest `count=48`; no Link/from-to pagination | Adequate for short recovery, not a general long-gap backfill |
| Cursor | Set after observation inserts; injected cursor-write failure does not advance it | PASS; replay deduplicates durable observations |
| Safety | GET-only allow-list; no account/order/trade/position route | Preserved |

OANDA documents M5 candles, bid/mid/ask components, UTC time and a `complete` flag in its [instrument definitions](https://developer.oanda.com/rest-live-v20/instrument-df/). Its [best-practices page](https://developer.oanda.com/rest-live-v20/best-practices/) recommends persistent HTTP connections and no more than two new connections per second.

## Implemented in R6.3

The existing transport now records safe diagnostic fields: sanitized path, granularity, duration, timeout/failure class, connection policy, OANDA `RequestID` or `X-Request-ID`, and `Retry-After`. Values are bounded printable response headers; request Authorization is never persisted. No retry, circuit, timeout, route, polling, price or candle rule changed.

## Recommended but not activated

Build a separately tested persistent-connection transport that serializes access, recreates the connection after protocol/EOF/TLS failures, never retries non-GET routes, and exposes a connection generation. Compare it with the present transport in a fresh owner-authorized read-only qualification. Do not infer that pooling fixes HTTP 504 until measured.
