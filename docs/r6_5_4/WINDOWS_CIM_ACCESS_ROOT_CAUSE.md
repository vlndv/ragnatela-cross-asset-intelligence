# Windows CIM access root cause

At 2026-12-10T01:34:56Z, the target Windows host executed the following
read-only comparisons as V1N\CodexSandboxOffline.

| Operation | Outcome |
|---|---|
| Get-CimInstance root/cimv2 Win32_Process, selected identity fields, own PID | 0x80041003 |
| Same class and own PID, ProcessId only | 0x80041003 |
| Get-CimInstance root/cimv2 Win32_OperatingSystem, Version only | 0x80041003 |
| Get-WmiObject root\cimv2 Win32_Process, ProcessId only | Access denied |
| Get-Process on the current shell | Success |
| Installed-wheel offline V5 provider calls, both Python versions | CIM:ACCESS_DENIED and WMI:ACCESS_DENIED |

V4's fixed Windows PowerShell helper enumerates Win32_Process in the default
root/cimv2 namespace. It fails before returning JSON when enumeration is
denied. This was not a denial confined to CommandLine or ExecutablePath on
individual processes. The observations establish an access boundary on the
management query in the tested token. They do not locate it conclusively in a
namespace ACL, provider security descriptor, or another host access check.
The PowerShell and packaged-runner contexts tested here used the same restricted
ordinary account. A different execution token was not assumed equivalent.

Microsoft documents the distinction between WMI namespace/provider checks and
other connection failures. This investigation made no permission, registry,
DCOM, service or auditing changes. [Microsoft WMI access troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/windows-server/system-management-components/scenario-guide-troubleshoot-wmi-connectivity-and-access-issues)
