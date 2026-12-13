# Same-run recovery and replay

| Evidence | Observed result |
| --- | --- |
| Rejected initial R6.9 preflight | Same still-current approval can use an unused bounded attempt slot |
| Expired approval or exhausted attempt slots | No new first admission |
| Crash before decision publication | Synced temporary receipt remains distinguishable from a published decision |
| Failure to publish admission after atomic consumption | Credential boundary denied and the consumption marker retained |
| Interruption at first fake credential before any GET | Restart denied on the existing marker, no synthetic GET and same 1,800-second cutoff |
| Frozen V7 interruption after local acknowledged write | Confirmed recovery retains the original deadline, charges and completed-arm identity |
| Frozen V7 unresolved write, altered journal anchor or changed boot | Recovery rejected by the frozen runner |
| Completed V7 fixture | STOPPED persisted, lease released and same-run resume rejected |

The combined signed path has no authorized resume entry point. A consumed approval deliberately fails closed after interruption. V7 recovery evidence covers a distinct historical contract. There is no qualified signed successor continuation after an acknowledged or uncertain send, after partial final evidence publication or at every crash boundary between STOPPED and release. No new recovery allowance was enabled.
