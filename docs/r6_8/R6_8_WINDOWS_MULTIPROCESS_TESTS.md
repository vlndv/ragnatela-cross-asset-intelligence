# Independent Windows process outcomes

The ordinary token was medium integrity, non-admin, session 1. Both Python 3.11.16 and 3.14.9 ran 95 ordinary cases, including 50 frozen host-identity cases and the real-time lease case. The R6.8 diagnostic additionally ran on both interpreters in the ordinary and restricted tokens. Relevant PIDs below belong only to synthetic processes. [Process reconciliation tests](R6_8_PROCESS_RECONCILIATION_TESTS.md)

| Required scenario | Evidence type | Actual outcome |
| --- | --- | --- |
| 1 · two simultaneous acquisitions | Real, barrier | 3.11 PID 10008 won generation 1, 18868 rejected. 3.14 PID 31396 won, 19296 rejected. The winners committed one run/cursor and integrity was `ok`. |
| 2 · two run IDs on the same root | Real, same barrier | The two fixture runs were distinct. The loser could not own the DB. |
| 3 · lexical root alias | Real, same barrier | Alias was resolved to the same database. |
| 4 · shared evidence, distinct DBs | Real, barrier | Holder PIDs 27280 and 20376. Contenders 5392 and 31572 received ResourceUnavailable. |
| 5 · shared port, distinct DBs | Real sockets | Holder PIDs 32544 and 8812. Contenders 30620 and 26496 received Windows error 10048. |
| 6 · readable unrelated Python | Real ordinary provider and scoped fixture | Child PIDs 17616 and 29316 had complete provider metadata and verified non-collector results in the diagnostic slice. |
| 7 · incomplete unrelated Python | Real restricted provider and injected command-line omission | No provider command lines. Missing provider fields remained unresolved. |
| 8 · redirector | Real ordinary child chains and deterministic launcher tests | Real redirector/base pairs 28056→17616 and 11984→29316 were corroborated for the fixture. Console/module self-chain tests use synthetic bound records. |
| 9 · disappears | Real barrier | Ordinary PIDs 25972 and 31116 present before and absent after. Blocked. |
| 10 · appears | Real barrier | Ordinary PIDs 22620 and 22592 absent before and present after. Blocked. |
| 11 · repeated PID | Simulated creation tick on real child sample | Reconciliation reported native identity changed or PID reused. |
| 12 · missing parent | Injected omission | Parent absent in both native and provider tables. Frozen membership message and blocking disposition retained. |
| 13 · inaccessible command line | Real denied token plus directed injection | No approved fallback metadata. Opaque readable command lines independently remained ambiguous. |
| 14 · restricted token | Actual medium-integrity session | CIM and WMI denied. Synthetic resource/crash tests ran. Host discovery unsupported. |
| 15 · ordinary token | Actual medium-integrity session | CIM worked and some global snapshots were clean. Full exact live attribution and current clock readiness were not established. |
| 16 · active SQLite holder | Independent contenders and classifier fixture | One holder accepted. Same-root live ownership blocked the other contender. |
| 17 · unknown SQLite state | Directed isolated corruption fixtures | Transactional authority rejected unknown, missing history, malformed and corrupt state. |
| 18 · pre-opened offline writer | Real independent processes | Offline PIDs 26424 and 27640 rejected under respective collectors 32544 and 8812, generation 1. |
| 19 · stale takeover | Frozen real and controlled clocks | Old generation could not write/release successor. Explicit real-time owner held generation 1 after 123.121715 s on 3.11 and 123.453087 s on 3.14. Contenders 4412 and 32272 rejected. |
| 20 · older database snapshot | Directed restore fixtures | Restored under a new identity, preserving cursor without reactivating stale authority. |
| 21 · partial reservation | Native bind failure | Evidence scope released when exclusive listener acquisition failed, then reacquired. |
| 22 · crash during acquisition | Real child exit | Ordinary PIDs 28728 and 23960 exited 86 inside acquisition before activation. No authority or mirror committed. Successor generation 1 acquired and released. |
| 23 · crash during shutdown | Real child exit | Ordinary PIDs 27676 and 15292 exited 87 in uncommitted STOPPED transaction. RUNNING and prior committed cursor persisted. Successor generation 2 acquired and released. Integrity remained `ok`. |
| 24 · concurrent API endpoint | Real sockets | Same exclusive listener collision as scenario 5. Scope unwound. |
| 25 · BELIAL-like independent service | Real harmless structured Python fixture | Verified only for the authorized fixture. Actual BELIAL identity was not certified and it was not touched. |

Restricted admission and shutdown crashes reproduced the same `NO_ACTIVE_AUTHORITY` and `RUNNING` outcomes and successors 1 and 2, independently of denied process discovery. In these tests no operational collector or provider traffic ran. Raw local JUnit and sanitized harness receipts are hashed in the manifest.
