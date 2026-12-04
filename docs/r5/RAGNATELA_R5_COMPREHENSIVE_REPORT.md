# RAGNATELA R5 Comprehensive Report

## Boundary and implementation

R5 began from verified R4 commit `3f53b567c6019104c4f04a4197ba4a5cb2acdff5` and tree
`08a7f6ed64f0a19502a58805fe6c592b6cfbe631` on the isolated
`research/r5-windows-endurance-qualification` branch. Main remained
`5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7`.

The operational change adds an explicitly authorized fixed-duration harness, monotonic deadline,
resource/WAL and health sampling, atomic ledgers, a zero-spend stop, health-state classification,
incident deduplication, provider outage closure on successful recovery, complete shutdown states,
and stricter service XML. It adds no provider, instrument, analytical calculation, execution route,
or automatic startup.

The protected R4 state remained outside the writer path. Its 254 observations, 13 relationships,
13 graph edges, 22 successful requests, zero gaps/events and deterministic snapshot were preserved.
All live and destructive tests used isolated state.

## Mandatory questions

1. Exact test start: the frozen four-hour test did not start. The bounded partial began
   `2026-12-04T11:54:53.079421Z`.
2. Exact finish: `2026-12-04T11:57:53.084148Z`.
3. Actual elapsed duration: 180.000 monotonic seconds.
4. Full four-hour test completed: no.
5. Collector healthy time: 12/12 samples were healthy from elapsed 0.016 through 165.000 seconds;
   the full 180-second segment had no unhealthy state before orderly stop.
6. Collection cycles: 3 harness cycles; two provider collection-run rows on the first cycle.
7. Authentic observations received: 54.
8. Newly persisted: 55 total, comprising 54 authentic and one derived spread.
9. Duplicate observations rejected: 0 live; one deliberate replay duplicate in synthetic recovery.
10. Provider requests: 2 live.
11. Failures: 0 live.
12. Missed source intervals: none detected for configured delayed daily sources; M5 metals were not
    configured and therefore not assessed.
13. Expected closures identified: no configured source closure occurred. OANDA absence was
    configuration/credential absence, not a market closure.
14. Controlled network interruption: PASS in isolated adapter-level validation; not injected into
    a live OANDA run.
15. Forced process termination: `PROCESS_CRASH_RECOVERY_PASS` in the synthetic isolated state.
16. Stale-lease recovery: `LEASE_RECOVERY_PASS`.
17. Cursor recovery: `CURSOR_RECOVERY_PASS`.
18. Duplicate prevention: PASS.
19. Incorrectly backdated observations: 0.
20. Database integrity checks: all executed checks returned `ok`.
21. Backup/restore research preservation: yes, for protected R4, official-source R5, and synthetic
    recovery checkpoints.
22. Existing observations preserved: yes; protected R4 remained 254.
23. Historical knowledge cutoffs preserved: yes; no R5 live record was visible before its window.
24. Original graph edges preserved: yes; protected R4 remained 13.
25. New relationship provenance: yes; two daily edges had relationship and source-observation IDs.
26. Historical snapshot reproduction after restart/restore: yes.
27. New prospective events: 0.
28. Real mature forward outcomes: 0.
29. Concurrent API/dashboard access: PASS in isolated recovered-writer validation.
30. Terminal closure left collection running: yes.
31. API interfaces read-only: yes; non-GET is 405 and no mutation/order route exists.
32. Credential leak: none detected.
33. API latency: writer-concurrent min/median/max 4.881/6.751/8.977 ms; stopped live-state
    min/mean/max 6.953/12.222/32.320 ms, 20/20 reads in each set.
34. Median working-set memory: 37,629,952 bytes.
35. Peak memory: 37,801,984 bytes including the final stop sample; periodic-profile maximum was
    37,670,912 bytes.
36. Total CPU use: 0.500 process CPU seconds at stop.
37. Database growth: 282,624 bytes from an empty state after WAL checkpoint; active WAL maximum
    1,339,032 bytes.
38. Maximum queue backlog: 0.
39. Alerts: yes. Healthy live samples generated none; synthetic tests verified stale/stopped,
    provider/gap, cursor, disk, backup and backlog rules plus incident deduplication/resolution.
40. Dedicated service account created: no.
41. Task Scheduler installed: no.
42. A 24-hour soak executed: no.
43. Remaining Windows configuration: owner-provisioned dedicated user, reviewed ACLs, installed
    executable, protected provider secret, persistent state/log/backup roots, registered reviewed
    XML, operational alert owner, and supervised logout/reboot/update/network tests.
44. Next owner approval: explicit approval for account/ACL provisioning and task registration; a
    separate exact-window approval is also required for the 24-hour soak.
45. 251-test baseline intact: yes. The original 251 passed before changes; the final suite contains
    those tests plus R5 additions.
46. Certified numerical fingerprints unchanged: yes, 74/74.
47. Broker mutation attempted: no.
48. Paid service used: no.
49. Protected projects unchanged: yes.
50. Publication scope: restricted to `research/r5-windows-endurance-qualification`; no main merge,
    release tag, PyPI upload, service installation, or VPS deployment.
51. Verified remote SHA: recorded in the final operator response after the non-force push because a
    Git commit cannot contain its own SHA.
52. Remaining 24/7 qualification work: approved OANDA credential; one complete frozen five-source
    four-hour run; separately authorized 24-hour soak; dedicated account/ACL provisioning; actual
    task registration plus logout/reboot/update/network/credential-expiry tests; backup schedule and
    alert ownership; and review of the full resource/completeness trends.

## Classifications

`FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL`; `FOUR_HOUR_TEST_NOT_COMPLETED`;
`NETWORK_RECOVERY_PASS`; `PROCESS_CRASH_RECOVERY_PASS`; `LEASE_RECOVERY_PASS`;
`CURSOR_RECOVERY_PASS`; `DATABASE_INTEGRITY_PASS`; `BACKUP_RESTORE_PASS`;
`WINDOWS_SERVICE_CONFIGURATION_REVIEW_PASS`; `WINDOWS_SERVICE_ACCOUNT_NOT_PROVISIONED`;
`TASK_SCHEDULER_INSTALLATION_NOT_AUTHORIZED`; `TWENTY_FOUR_HOUR_SOAK_NOT_EXECUTED`;
`NOT_24_7_SOAK_QUALIFIED`; `RAGNATELA_RESEARCH_ONLY`;
`MARKET_MEMORY_ENGINEERING_PASS`; `TEMPORAL_GRAPH_ENGINEERING_PASS`;
`READ_ONLY_INTELLIGENCE_API_PASS`; `INSUFFICIENT_PROSPECTIVE_EVIDENCE`;
`NO_DEFENSIBLE_CANDIDATE`; `NOT_AUTHORIZED_FOR_BROKER_EXECUTION`.
