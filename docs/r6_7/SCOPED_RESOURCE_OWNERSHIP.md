# Scoped resource ownership

| Resource | Authority and collision behavior |
| --- | --- |
| State SQLite | Local fixed volume on Windows, canonical path, stable single-link file identity, atomic SQLite writer reservation and generation fence. |
| Evidence root | Stable sibling file with a nonblocking Windows byte-range lock. On POSIX the corresponding descriptor holds an exclusive file lock. The owner closes its descriptor to release it. A replacement cannot revoke a held grant by deleting a JSON lease. |
| Journal and checkpoint | Bound to the same evidence scope. Initial freshness and recovery binding still apply. Resume rechecks mutable evidence after acquisition. |
| API listener | The actual WSGI listener acquires `SO_EXCLUSIVEADDRUSE` before binding on Windows. The socket stays held by the serving process. The V7 transport comparison has no inbound listener. |
| Backup directory | Shareable across different target names. Each target uses private staging and, for an identical target, atomic no-replace publication. |
| Stop namespace | Bound to one canonical state database. The incoming collector may clear a stale signal only after an authoritative acquisition decision and before the owner is announced. Operator stop remains an explicit command. |

The V7 path verifies authorization, clock, roots and mandatory discovery before getting the evidence reservation. It rechecks fresh roots or the resume checkpoint under the guard, then acquires SQLite before credentials and workload. Endurance paths hold the evidence reservation before state and listener use. Open sockets and SQLite leases are cleaned up through their own scopes. The evidence guard is retained through final independent reports. A process exit releases the kernel lock and the same stable guard file can be opened for a new grant. Progress remains bound to the receipt and checkpoint. An abandoned or incomplete root does not become a fresh root.

The design covers cooperating local processes and a trusted directory hierarchy. Moving, deleting or substituting live protected files through out-of-band administrative access is outside the supported recovery path. Network shares and removable Windows volumes are rejected for write authority. [Windows byte-range lock](https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/locking) · [Windows exclusive binds](https://learn.microsoft.com/en-us/windows/win32/winsock/using-so-reuseaddr-and-so-exclusiveaddruse)
