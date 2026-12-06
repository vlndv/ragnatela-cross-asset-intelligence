# R6.2 Comprehensive Report

## Root cause

1. `run_r6_qualification()` omitted renewal after acquiring `ProcessLease`.
2. `run_bounded_endurance()` had the same defect; `CollectorService.run_forever()` renewed only from its returning main loop. No other production writer remains on V1 ownership.
3. No. V1 read/token-check/temp-replace was separable from takeover and unrelated to database writes.
4. The unsafe precondition was reproducible; R6.1 stopped before an actual second writer. R6.2 deliberately reproduced takeover and proved the stale writer would have lacked V1 database fencing.
5. No duplicate writer was observed in R6.1.
6. Fresh ownership, atomic takeover and no-stale-owner-write invariants were violated; durable state and false-success guarantees were incomplete.

## Ownership

7. SQLite WAL plus `BEGIN IMMEDIATE`, immutable random token and monotonic generation.
8. A serialized singleton-row compare/update assigns a new token and generation.
9. One bounded supervisor updates authoritative UTC heartbeat under the same serialized ownership check.
10. Configured 15 seconds; the real test used five seconds only to exercise the unchanged 120-second boundary faster between samples, not to change expiry.
11. Fresh `ACTIVE` ownership raises `ActiveOwnershipError`; independent-process contention produced one winner.
12. Stale takeover is one database transaction, records predecessor history and advances generation.
13. Generation starts at 1 and increases on every new acquisition; it is never inherited.
14. PID is evidence only. Token and generation authorize, so PID reuse cannot restore authority.
15. Database locking supplies cross-process authority. The mirror uses atomic replacement with bounded retry for Windows open-handle contention and is non-authoritative.

## Write fencing

16. Observation writes are fenced.
17. Cursor writes are fenced.
18. Relationship, graph-node and graph-edge writes are fenced.
19. Prospective event/outcome and history writes are fenced.
20. Service-state and operational-alert writes are fenced.
21. No. A mismatched, released or expired fence raises `OwnershipLostError` before mutation.
22. No. Release compares owner ID/token/generation and cannot remove the successor mirror.
23. Offline writers are explicit and rejected while the target ownership row is `ACTIVE`; isolated databases remain supported.

## Recovery

24. Yes: 121.609151 measured seconds, `2026-12-06T10:30:02.418804Z`–`10:32:04.027955Z`.
25. Yes; contender PID 24016 was rejected while owner PID 17140 retained generation 1.
26. Yes. An injected heartbeat failure latched the supervisor and made health assertion terminal; no reacquisition occurred.
27. Yes. A killed transaction rolled back, health reported `CRASHED`, integrity was `ok`, and generation 2 recovered.
28. Yes. Contention and stale takeover both serialized.
29. Yes. Recovery persisted a new cursor without regressing prior state.
30. Yes. Duplicate observation identity remained unique and stale inserts were rejected.
31. Yes. `STOPPED` was durable before release.
32. Abrupt death is reconciled as `CRASHED`, later `STALE`, or `UNKNOWN` when evidence conflicts; never fabricated `STOPPED`.

## Research

33. Yes. Existing observation/revision data was not migrated in place; R6.1 database hash remained `452e7c...d6858`.
34. Yes: 74/74 on Python 3.11 and 74/74 on Python 3.14.
35. Yes. Graph schemas/history remain append-only; new writes add fencing only.
36. Yes. Backup/restore and snapshot regressions reproduced deterministic fingerprints.
37. No future-data leakage was introduced; known-at/first-available tests passed.

## Engineering

38. Yes: Python 3.11.16, 291 passed and one separately qualified slow test skipped.
39. Yes: Python 3.14.9, 291 passed and one separately qualified slow test skipped.
40. Yes: focused matrix 54 normal tests plus independent real-time gate; mandatory scenarios are mapped in testing reports.
41. Yes: Ruff 0.17.6 check and format-check passed changed paths.
42. Yes: compileall, wheel, sdist, Twine and installed-wheel imports passed.
43. Yes with review: dependency audit had no known vulnerabilities, Bandit had zero high findings, staged secret scan had zero findings. Billing-backed cloud scan was not launched.
44. No broker mutation or account endpoint was attempted.
45. USD 0.

## Governance

46. Yes. R6.1 public/private hashes are recorded and unchanged; classification remains partial.
47. Yes: `RAGNATELA_R6_24H_PROTOCOL_V2`; V1 remains unchanged.
48. `a7e6d76946d179de5964023fa183cf587fc66406`.
49. `ee5ec3f49379d93d68ca365e2cd8f7707832d7a8958f51ee18f88b7f089d30fc`.
50. No new 24-hour run started. Only isolated synthetic engineering tests ran.
51. No Task Scheduler or automatic startup was installed.
52. Protected main was not modified or merged.
53. The final remote branch SHA is recorded after publication in the final manifest; executable candidate remains item 48.
54. A separate owner decision must authorize the draft V2 receipt, exact candidate, proposed run/root identities and zero-cost/no-trading constraints with a fresh offset-aware `approved_at`, followed by full preflight. Until then: `NEW_24H_RUN_NOT_AUTHORIZED`.

## Test-matrix mapping

Normal owner, simultaneous acquisition, generation change, heartbeat failure, mirror replacement tolerance, database transaction failure, delayed cycle supervision, process kill in transaction, crash before commit, stale dead/live PID, PID-reuse-safe token authorization, stale write/release rejection, graceful/emergency stop, restart, restore, API/terminal readers and isolated offline writing are covered by R6.2 tests plus existing R2–R6 suites. The live-owner boundary is the separately recorded actual-time test. No claim is made that a mock test represents a real upstream outage or a 24-hour run.
