# Windows execution contexts and current launch blockers

| Check | Actual observation |
| --- | --- |
| Ordinary review token | `V1N\valen`, Windows session 1, medium integrity `S-1-16-8192`, Administrator role false. Both Python versions exercised independent NTFS fixtures. |
| Restricted review token | `V1N\CodexSandboxOffline`, session 1, medium integrity, Administrator role false. Both Python versions exercised the same NTFS fixtures. |
| Ordinary Windows process discovery | `CIM:OK` on both. The native/provider reconciliation reported 12 and 13 issues in the two concurrent fixture executions and the classifier returned before individual external decisions. Synthetic child image, command line and creation time were present. |
| Restricted discovery | `CIM:ACCESS_DENIED`, `WMI:ACCESS_DENIED` on both. Native metadata preserved the synthetic child's image and creation time, but command line was unavailable. Frozen discovery remained blocked. |
| Harmless installed launchers | Wheel imports plus `ragnatela --help` and `python -m ragnatela --help` on Python 3.11.16 and 3.14.9. Both help entry points also exited zero under the restricted token. |
| Exact ordinary Git checkout | Detached V7 executable HEAD and tree matched without a trust override. The checkout reported clean. The exact frozen Git verifier passed and the V7 canonical fingerprint matched. |
| Windows Time | W32Time running, Leap Indicator 0, stratum 5, phase offset −0.0308857 s within 2 s. Last Sync Error was 2 because stale time data was available. The frozen clock function accepted the sample because it evaluates source, leap indicator and offset and does not consume the error field. The owner's separate no-current-error readiness requirement remains blocked. |
| Actual BELIAL and launch chain | No new independent BELIAL verdict or full V7 runner attribution was established. No operational collector ran and no BELIAL process was stopped, changed or reclassified from its name. |

The ordinary Windows launch gates were not cleared. The clock's current error is a separate blocker from process-discovery completeness. The ordinary observations came from offline fixture processes and harmless help invocations. They do not classify every external process under the exact live invocation. Restricted-token discovery failure is evidence about that token.
