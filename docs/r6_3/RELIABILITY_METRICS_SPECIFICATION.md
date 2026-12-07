# Reliability Metrics Specification

Metrics are provider- and source-specific and must be reported over an explicit UTC interval.

| Metric | Definition |
|---|---|
| HTTP attempt success | Successful eligible HTTP attempts / all attempts |
| Collection-cycle success | Successful collection runs / admitted collection runs; circuit-open skips separate |
| Retry exhaustion | Failed collections after final attempt / admitted collections |
| Provider availability | Time with successful fresh provider response / scheduled provider time |
| Recovery latency | First successful collection time minus failure completion time |
| Data freshness | Receipt time minus bar-open time minus interval duration |
| Candle coverage | Expected completed intervals with provider observations / expected open-market intervals |
| Gap closure | Closed gaps / created gaps, with closure latency distribution |
| Duplicate rate | Duplicate insert rejections / candidate observations |
| Request budget | Credits consumed and percentage of minute/day entitlement |
| Provider disagreement | Matched bar differences by separately identified price basis; never an error by default |

Report P50/P95/P99 only with sample counts and never describe a short run as 24/7 evidence. Distinguish HTTP failures recovered inside a cycle from exhausted cycles. Separate market closure, circuit-open time, deliberate test faults, delayed H.10/H.15 publication and unexpected provider failures.

Recommended dimensions are provider ID, endpoint class, instrument, interval, attempt, connection generation, HTTP status, failure class and entitlement class. Secrets, raw authorization headers and restricted payloads are forbidden labels.
