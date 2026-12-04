# RAGNATELA R5.1 Executive Report

R5.1 securely qualified the owner-provisioned OANDA practice credential, completed an independent
four-hour five-source supervised run, and passed its scheduled recovery and continuity gates.

Candidate-03 ran from `2026-12-04T16:19:14.964349Z` through
`2026-12-04T20:19:15.537525Z` for 14,400.573173 monotonic seconds. It received 98 authentic metal
candles and persisted those plus 49 derived gold/silver ratios. H.10 and H.15 were each checked once
at their preserved six-hour cadence and correctly returned no new daily rows.

The adapter timeout recovered, the verified collector crash rejected an active lease and recovered
after stale expiry, loopback API and eight-screen terminal reads remained independent, and both
online and final backups restored exactly. Two genuine OANDA HTTP 504 attempts recovered within
bounded retry. Final SQLite integrity was `ok`; historical known-at state reproduced; no duplicate,
cursor regression, orphan edge, missing relationship provenance or uncontrolled process remained.

Resource evidence contains 480 samples: median working set 60,196,864 bytes, peak 60,780,544
bytes, aggregate collector CPU time 24.625 seconds, peak WAL 4,128,272 bytes and peak queue zero.
The database grew 1,699,840 bytes. API latency was 16.0011 ms median, 33.1523 ms P95 and 44.5321
ms maximum across 480 expected results.

This supports `FOUR_HOUR_SUPERVISED_ENDURANCE_PASS`, not 24/7 qualification. No service account or
Task Scheduler task was created; no 24-hour soak ran; research and broker-execution prohibitions
remain unchanged.
