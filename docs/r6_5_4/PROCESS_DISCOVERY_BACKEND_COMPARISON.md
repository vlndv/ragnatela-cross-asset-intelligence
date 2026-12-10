# Process discovery backend comparison

| Source | Evidence | Production decision |
|---|---|---|
| CIM Win32_Process | Process ID, parent, creation, image, command line; provider may return blanks or deny calls | Primary; use only corroborated results |
| WMI Win32_Process | Same class and requested fields through Windows PowerShell's WMI command | Fallback only on explicit provider access denial or unavailability |
| Toolhelp and query-limited handles | Inventory with PID and parent, physical image, exact creation ticks and session | Independent evidence around the provider query. Alone it cannot attest external arguments. |
| Existing event logs | Historical records contingent on configured logging and permitted access | No production dependency or enablement; an event record is not a current process table |
| Version-dependent NT command-line information class | Diagnostic evidence under existing query-limited rights, not a documented stable class for production | Used only by the separate help diagnostic and forensic corroboration; excluded from the shipped discovery path |

Only fixed local management queries and documented, query-limited process
operations are used in production. No dependency, direct remote memory
reads, debug privileges or broad process rights were added. Unrecognized CIM
failure, malformed output, timeout, or a supposedly successful but incomplete
snapshot blocks. Native-only observations are recorded as partial, never
promoted to complete identity.

Sources describe the fields and read access of the supported interfaces.
[Win32_Process](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-process)
[Toolhelp enumeration](https://learn.microsoft.com/en-us/windows/win32/procthread/process-enumeration)
[Process access rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights)
[GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
[NT query interface limitations](https://learn.microsoft.com/en-us/windows/win32/procthread/zwqueryinformationprocess)
