# Offline adapter qualification

Tests routed the actual V7 runner's credential callback through the R6.9 admission function with synthetic authorization, clock and process seams. The runner held its actual evidence reservation and SQLite generation at that boundary. The fixture rechecked a real fenced transaction. The fake transport used the real V7 guard and journal and synthetic responses. No production dispatch or test bypass was added to the provider.

| Injected condition | Disposition before the synthetic credential |
| --- | --- |
| Invalid signature | Rejected |
| Expired approval | Rejected |
| Audit ACL failure | Rejected |
| Windows Time error 2 | Rejected |
| Unresolved process identity | Rejected |
| Resource conflict | Rejected |
| Audit decision publication failure | Rejected |
| Unverified runtime identity | Rejected |
| Passing synthetic gates | Fake credential reached once, 120 charges, STOPPED and owner released |

A passing run used the original 1,800-second monotonic window. The real installed CLI still enters only the diagnostic path. The signed controls have no qualified production admission or resume route. Evidence is specific to the offline test callback and actual Windows diagnostics.
