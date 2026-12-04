# RAGNATELA R5.1 Comprehensive Report

## Outcome

Candidate-03 completed an independent five-source four-hour supervised qualification and satisfied
the frozen gates. Candidate-02 remains a separate partial attempt and contributes no elapsed time.

## Mandatory questions

1. R3 used the token from its process environment; R5 had neither that process value nor a
   RAGNATELA Credential Manager entry.
2. R5/R5.1 configuration absence was confirmed. The theory that R3's value was confined to its
   originating shell remains suspected rather than historically provable.
3. Candidate-03 used the owner-provisioned `WINDOWS_CREDENTIAL_MANAGER` source at the exact
   RAGNATELA target.
4. No secret was copied from another project.
5. No secret was disclosed.
6. Yes. `api-fxpractice.oanda.com` was enforced with no production fallback.
7. Yes. Only allow-listed HTTPS GET instrument-candle paths were transmitted.
8. Yes, authentication passed.
9. Yes, XAUUSD passed.
10. Yes, XAGUSD passed.
11. Yes. Authentic completed candles contained mid, bid and ask components.
12. No account-state or execution endpoint was accessed.
13. Candidate-03 start: `2026-12-04T16:19:14.964349Z`.
14. Candidate-03 finish: `2026-12-04T20:19:15.537525Z`.
15. Actual monotonic elapsed duration: 14,400.573173 seconds.
16. Yes, the full four-hour requirement was completed.
17. Collector uptime: 14,272.111624 seconds.
18. Provider requests: 483 (481 successful; two transient HTTP 504 attempts recovered on retry).
19. Authentic newly available observations received: 98.
20. Newly persisted observations: 147 (98 metal and 49 derived ratio records).
21. Duplicate observations rejected: zero; no duplicate was persisted.
22. New gaps: one deliberately injected timeout gap; it was closed. No real gap remained open.
23. Yes. OANDA both metals and the H.10/H.15 five-source configuration were exercised.
24. Yes. H.10/H.15 were checked once when their preserved six-hour cadence became eligible; zero
    new daily rows was correctly treated as no change.
25. Yes, deliberate adapter network recovery passed in 8.504207 seconds.
26. Yes, forced process recovery passed in 119.957342 seconds including stale expiry.
27. Yes, active-lease rejection and stale-lease archival passed.
28. Yes, all cursors remained present and non-regressing; OANDA advanced after restart.
29. No observation was lost.
30. No record was fabricated.
31. Yes, all Candidate-03 SQLite checks returned `ok`.
32. Yes, both scheduled and final backup/restore comparisons passed.
33. Yes. Initial 222 Market Memory observations remained intact; final count was 369.
34. Yes. Graph edges increased append-only from 54 to 161 with zero orphans.
35. Yes. The pre-run known-at fingerprint
    `cdca41b5a92752d4126c60c144249886e0c4aff4c7492c2a12efdfc4d641b993` reproduced after the run.
36. Yes. The Intelligence API remained authenticated, loopback-only and read-only.
37. Yes. Forty-eight concurrent probe sets produced 480 expected API results with zero failures.
38. Yes. The actual terminal and every scheduled projection used genuine metal observations.
39. Yes. Terminal closure left the collector, lease and heartbeat running.
40. Median working-set memory: 60,196,864 bytes.
41. Peak working-set memory: 60,780,544 bytes.
42. Aggregate collector CPU time across three process segments: 24.625 seconds.
43. Database growth: 1,699,840 bytes (1,327,104 to 3,026,944 bytes).
44. Maximum WAL size: 4,128,272 bytes.
45. Maximum queue backlog: zero.
46. Yes. Health retained conservative `DEGRADED` state from historical failed-run evidence and
    recorded `STALE` during the crash. The data-gap alert was deduplicated and resolved.
47. Yes, the explicit per-user credential target is compatible after separate provisioning under a
    future dedicated identity.
48. No Windows service account was created.
49. Task Scheduler was not installed.
50. No 24-hour soak was run.
51. Separate authorization is required to create/ACL the identity, register Task Scheduler and run
    the 24-hour soak and reboot/logout/update tests.
52. Yes: Python 3.11.16, 275 passed.
53. Yes: Python 3.14.9, 275 passed.
54. Yes: 74/74 numerical fingerprint tests passed unchanged.
55. No broker mutation occurred.
56. No paid data or inference was used.
57. Protected trading projects were unchanged.
58. Publication is restricted to `research/r5-1-oanda-credential-endurance`.
59. The verified remote SHA is reported after the final normal push; a commit cannot contain its own
    SHA.
60. Genuine 24/7 qualification still requires the separately authorized 24-hour soak, dedicated
    identity/ACL/task installation and real reboot/logout/update/sleep/network/rotation operations.

## Additional research lifecycle evidence

Final state contains eleven prospective events/outcomes: six outcomes remain `PENDING` and five are
explicitly `MISSING`. No outcome was falsely labeled mature and no event was fabricated.

## Classifications

`OANDA_CREDENTIAL_CONFIGURATION_PASS`; `OANDA_AUTHENTICATION_PASS`;
`OANDA_READ_ONLY_MARKET_DATA_QUALIFIED`; `FOUR_HOUR_SUPERVISED_ENDURANCE_PASS`;
`NETWORK_RECOVERY_PASS`; `PROCESS_CRASH_RECOVERY_PASS`; `LEASE_RECOVERY_PASS`;
`CURSOR_RECOVERY_PASS`; `DATABASE_INTEGRITY_PASS`; `BACKUP_RESTORE_PASS`;
`RAGNATELA_RESEARCH_ONLY`; `MARKET_MEMORY_ENGINEERING_PASS`;
`TEMPORAL_GRAPH_ENGINEERING_PASS`; `READ_ONLY_INTELLIGENCE_API_PASS`;
`NO_DEFENSIBLE_CANDIDATE`; `NOT_AUTHORIZED_FOR_BROKER_EXECUTION`;
`TWENTY_FOUR_HOUR_SOAK_NOT_EXECUTED`; `WINDOWS_UNATTENDED_STARTUP_NOT_AUTHORIZED`.
