# R6.5 Hypotheses and Metrics

## Frozen hypotheses

| ID | Hypothesis | Decision rule |
|---|---|---|
| H1 | Persistence reduces connections per successful GET | Compare raw connections/successful GET by arm |
| H2 | Persistence may reduce latency | Compare P50/P95/P99 with block/order context; exploratory |
| H3 | Persistence may reduce HTTP 504 rate | Never established when no events or too few clustered incidents occur |
| H4 | Persistence does not worsen recovery | Include stale sockets, retries, exhaustion and recovery latency |
| H5 | Candle interpretation is equivalent | Canonical field/identity comparison with timing tolerance |
| H6 | Ownership, fencing and shutdown remain safe | Mandatory mechanical gates must all pass |

## Denominators

- HTTP attempt success: successful HTTP attempts / all transmitted GET attempts.
- Collection success: successful collection cycles / attempted collection cycles.
- 504 rate: status-504 responses / all transmitted GET attempts.
- Retry exhaustion: exhausted collection cycles / attempted collection cycles.
- Connection efficiency: established connections / successful GETs.

Stale-socket failures, 504s and retry attempts remain in denominators. Budget refusals are protocol stops and reported separately because no GET was transmitted.

## Analysis

Report raw counts, percentages, Wilson 95% intervals, arm differences, missing blocks, exclusions and deviations. Report connection generation, reuse, age, idle duration and requests/connection. Group attempt records by provider-incident window before interpreting uncertainty; within-incident requests are correlated.

`summarize_attempts` deliberately returns `NOT_ESTABLISHED_NO_HTTP_504_EVENTS` when no 504 is observed and an insufficiency warning when events exist in a short clustered study.
