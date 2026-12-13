# The eight historical CIM reconciliation issues

The original R6.7 file matches its SHA-256 in the committed R6.7 manifest, `d0a67b9dab2e4eceef61aae087f5039c623fc85fd9832e4a0dd248e35319c053`. It records `CIM:OK`, eight issues, and `full_live_runner_ancestry_exercised=false`. Its UTC last-write time is `2026-12-13T14:29:05.3059054Z`. That is filesystem metadata. The audit's exact sample time was not embedded. The recorded command retained counts only. No per-issue payload was found alongside the original.

The R6.7 report identifies an ordinary non-elevated Windows session. Separate R6.7 records establish `V1N\valen`, session 1 and medium integrity for the ordinary qualification context. The eight-issue JSON does not independently bind those token fields to its sample. PID, executable path, creation time, parent links, redirector and state-root evidence are absent. `CIM:OK` records a successful query and no WMI fallback for that observation.

| Receipt ordinal | Historical reason code and identity | Resource threat or classification |
| --- | --- | --- |
| 1 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 2 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 3 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 4 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 5 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 6 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 7 | `NOT_RECONSTRUCTABLE` | Unassigned |
| 8 | `NOT_RECONSTRUCTABLE` | Unassigned |

The ordinals enumerate the recorded count. They do not represent recovered PIDs or ordering. Fresh ordinary diagnostics recorded 9 and 2 membership issues, followed by three issue-free discovery samples. While qualification processes were active, two additional ordinary samples had 4 and 9 membership issues. Separately controlled Windows children entered and left the native sampling interval and produced the frozen membership message. A missing parent absent from all injected tables produces that same generic message. These independent observations cannot assign any of the historical eight to actual conflicts, exit, new process, PID reuse, redirector, parent, BELIAL, permissions or the audit helper. [Root cause](R6_8_ROOT_CAUSE_ANALYSIS.md)
