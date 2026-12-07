# R6.4 Retry and Circuit Preservation

The frozen collector policy remains:

| Property | Value |
|---|---:|
| Initial attempts | 1 |
| Additional retries | 3 |
| Maximum attempts | 4 |
| Delays | 1, 2, 4 seconds |
| Exhausted collections before circuit opens | 5 |
| Reset | 300 seconds |

R6.4 did not change `ObservatoryConfig` or the `collect_provider` retry loop. The only service-ledger change copies the authoritative collector `retry_count` into `details.attempt_number`, keeping attempt and connection generation separate.

The R6.3 deterministic cases remain authoritative and passed in both full suites:

- one 504 then success;
- three 504s then fourth-attempt success;
- four 504s then failed collection and open gap;
- two exhausted collections followed by recovery and gap closure;
- five exhausted collections then circuit open until the frozen reset;
- persistence failure without cursor advancement.

An experimental transport recreation is never an application attempt and never performs a GET by itself. HTTP 504 stays `FAILED` with `UPSTREAM_GATEWAY_HTTP_STATUS`; exhaustion, gap and warning history remain collector responsibilities.
