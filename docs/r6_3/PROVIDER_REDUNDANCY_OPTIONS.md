# Provider Redundancy Options

| Criterion | A — OANDA primary only | B — independent secondary | C — controlled failover |
|---|---|---|---|
| Integrity | One stable provenance | Strong if streams remain separate | Highest provenance risk at switch boundaries |
| Disagreement | Not measurable | Explicitly measurable | Can contaminate continuity unless segmented |
| Continuity | Existing history preserved | Two independent histories | Primary series must split on source change |
| Credits/cost | Existing zero expenditure | Twelve Data requires paid commodity access | Same plus standby consumption/planning |
| Downtime | Gaps remain visible | Secondary may remain available | May reduce apparent gaps after qualification |
| Gap recovery | OANDA backfill only | Independent coverage, not substitution | Explicit source-qualified recovery possible |
| Complexity | Lowest | Moderate | Highest: policy, state machine, alerts and research semantics |
| Maintenance | One adapter | Two adapters/licences | Two adapters plus failover governance |

## Recommendation

Choose Option A now: retain OANDA, add safe transport evidence, and separately fixture-qualify persistent connections. This addresses a demonstrated weakness without introducing an unentitled provider.

Option B is the preferred future redundancy shape if a secondary provider becomes entitled and empirically qualified. It preserves independent source identities and allows availability/disagreement measurement.

Do not implement Option C in R6.3. Failover needs explicit switch criteria, series segmentation, downstream source-aware queries, independent gap semantics and owner authorization. It must never write Twelve Data observations under `OANDA_PRACTICE_CANDLES` or present a blended time series.
