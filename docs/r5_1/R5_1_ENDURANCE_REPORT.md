# R5.1 Four-Hour Endurance Report

## Classification

`FOUR_HOUR_SUPERVISED_ENDURANCE_PASS` for Candidate-03.

- Start: `2026-12-04T16:19:14.964349Z`.
- Finish: `2026-12-04T20:19:15.537525Z`.
- Monotonic elapsed: 14,400.573173 seconds.
- Collector uptime: 14,272.111624 seconds.
- OANDA collection runs: 240 (239 successful plus one deliberate adapter failure).
- Total provider collection runs: 242, including one H.10 and one H.15 run.
- Provider requests: 483; 481 successful and two transient HTTP 504 attempts recovered by retry.
- Authentic observations received: 98.
- Newly persisted: 147 (49 XAUUSD, 49 XAGUSD and 49 gold/silver ratios).
- Duplicate rejections: zero.
- New gaps: one deliberate timeout gap, closed on recovery; no real interval gap remained open.
- Estimated expenditure: USD 0.

Candidate-02 is separately retained as `FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL` after
7,319.231931 seconds. None of its elapsed time is credited to Candidate-03.

All scheduled network, crash/lease, API/terminal and backup/restore gates passed. SQLite integrity
was `ok`; no broker mutation or uncontrolled restart occurred.
