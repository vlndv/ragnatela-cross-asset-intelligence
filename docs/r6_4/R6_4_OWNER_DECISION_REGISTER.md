# R6.4 Owner Decision Register

| Decision | Current state | Owner action required |
|---|---|---|
| Accept offline R6.4 engineering candidate | Ready for review | Review candidate `00f62c9ce39752210e3697eebc78527ffc8300b8` |
| Merge to production/main | Not authorized | Separate approval after live qualification; not recommended now |
| Enable persistent mode | Not authorized | New protocol and receipt must select `PERSISTENT_EXPERIMENTAL` |
| Send live OANDA comparison requests | Not authorized | Approve endpoint, credential source, request budget and run identity |
| Start an endurance experiment | Not authorized | Separate duration/budget/stop authorization |
| Change retry/circuit/timeout gates | Not proposed | Separately versioned protocol amendment if desired |
| Claim 504 remediation | Unsupported | Requires controlled live evidence |

Recommended present decision: accept the candidate for owner live-qualification review only. Keep `PER_REQUEST` operationally active until an independently authorized comparison demonstrates benefit without new stale-socket or resource regressions.
