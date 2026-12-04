# RAGNATELA R5.1 Comprehensive Report

## Outcome

The secure credential boundary is implemented and qualified offline. The authorized credential
itself is not present in either approved RAGNATELA source. Therefore provider and endurance work
stopped at the frozen start gate without a network request or background process.

## Mandatory questions

1. R3 had the owner's token in its process-environment configuration; R5/R5.1 had no token in
   process, user or machine environment and no exact RAGNATELA Credential Manager entry.
2. The R5/R5.1 configuration absence is confirmed. The theory that R3's value existed only in its
   originating shell is suspected, not proven.
3. No credential source was used for live R5.1 access. R3 documents process environment; R5.1
   checked process environment and the exact RAGNATELA Credential Manager target.
4. No secret was copied from another project.
5. No secret was disclosed.
6. Yes, code enforces `api-fxpractice.oanda.com` with no production fallback; live authentication
   was not attempted.
7. Yes, only the two allow-listed instrument-candle GET paths can be transmitted.
8. Authentication was NOT_ATTEMPTED.
9. XAUUSD was NOT_TESTED.
10. XAGUSD was NOT_TESTED.
11. No authentic R5.1 bid/ask candle was returned; intercepted synthetic MBA parsing tests pass.
12. No account-state or execution endpoint was accessed.
13. Four-hour start timestamp: none.
14. Four-hour finish timestamp: none.
15. Actual elapsed duration: 0 seconds.
16. The four-hour requirement was not completed.
17. Collector uptime: 0 seconds.
18. Provider requests: 0.
19. Authentic observations received: 0.
20. Newly persisted observations: 0.
21. Duplicates rejected: 0.
22. Gaps recorded: 0.
23. No; the five-source prerequisite was blocked before current OANDA qualification.
24. The delayed-source cadence contract remains correct in code/tests but was not exercised in an
    R5.1 run.
25. R5.1 network recovery was not executed; the preserved R5 synthetic test remains passing.
26. R5.1 process recovery was not executed; the preserved R5 synthetic test remains passing.
27. R5.1 lease recovery was not executed; regression remains passing.
28. R5.1 cursor recovery was not executed; regression remains passing.
29. No observation was lost; none was requested or written.
30. No record was fabricated.
31. No R5.1 database existed to check; SQLite integrity regression and prior R5 evidence pass.
32. No R5.1 backup/restore was executed; prior R5 evidence and regression pass.
33. Yes. Existing Market Memory was preserved by making no writer change.
34. Yes. Existing Knowledge Graph history was preserved and no edge was added.
35. Snapshot reproducibility remains regression-qualified; no new live snapshot was produced.
36. Yes in regression: the API remains authenticated, loopback and GET-only. No live session ran.
37. No R5.1 concurrent live reads were executed.
38. No live terminal was launched because no genuine R5.1 data existed.
39. Terminal closure was not re-tested in R5.1; preserved R5 independence evidence remains passing.
40. Median memory: not measured; no endurance samples.
41. Peak memory: not measured.
42. Total collector CPU time: 0 seconds.
43. Database growth: 0 bytes; no database created.
44. Maximum WAL growth: 0 bytes.
45. Maximum queue backlog: 0; no collector queue existed.
46. Yes. The diagnostic accurately reported NOT_STARTED/CONFIGURATION_NOT_PRESENT and did not
    declare healthy.
47. Yes, after provisioning under the future identity. Credential Manager is per-user and the exact
    target must be created in that identity's vault.
48. No Windows service account was created.
49. Task Scheduler was not installed.
50. No 24-hour soak was run.
51. Separate explicit authorization is needed to create/ACL a service identity, register Task
    Scheduler and execute a 24-hour unattended soak.
52. Yes: Python 3.11.16, 271 passed.
53. Yes: Python 3.14.6, 271 passed.
54. Yes: 74/74 numerical fingerprints passed unchanged.
55. No broker mutation occurred.
56. No paid data or inference was used.
57. Protected projects were unchanged.
58. Publication is restricted to `research/r5-1-oanda-credential-endurance`.
59. The verified remote SHA is reported after the normal push in the final operator response; a
    commit cannot contain its own SHA.
60. Remaining gates are credential provisioning, current OANDA authentication/entitlement, a full
    five-source four-hour run with scheduled recovery/readers/backup, a separately authorized
    24-hour soak, and separately approved account/ACL/task/reboot/logout/update/network/rotation
    qualification.

## Classifications

`OANDA_CREDENTIAL_CONFIGURATION_BLOCKED`; `OANDA_AUTHENTICATION_NOT_ATTEMPTED`;
`OANDA_PROVIDER_QUALIFICATION_BLOCKED`; `FOUR_HOUR_TEST_NOT_COMPLETED`;
`RAGNATELA_RESEARCH_ONLY`; `MARKET_MEMORY_ENGINEERING_PASS`;
`TEMPORAL_GRAPH_ENGINEERING_PASS`; `READ_ONLY_INTELLIGENCE_API_PASS`;
`NO_DEFENSIBLE_CANDIDATE`; `NOT_AUTHORIZED_FOR_BROKER_EXECUTION`;
`TWENTY_FOUR_HOUR_SOAK_NOT_EXECUTED`; `WINDOWS_UNATTENDED_STARTUP_NOT_AUTHORIZED`.
