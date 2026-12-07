# R6.5.2 Preserved Protocol Constraints

The transport implementation and research data are unchanged. V3 changes conflict
classification and identity binding only.

| Constraint | Preserved value |
|---|---|
| Read-only routes | `/v3/instruments/XAU_USD/candles`, `/v3/instruments/XAG_USD/candles` |
| Query | `count=48`, `granularity=M5`, `price=MBA`, `smooth=false` |
| Schedule | 30 one-minute blocks; odd A/B, even B/A; 60 serialized arms |
| Duration | maximum 1,800 seconds; immutable deadline |
| GET budget | maximum 480 transmitted attempts |
| Retry budget | initial attempt plus three retries; delays 1/2/4 seconds |
| Circuit breaker | five exhausted cycles; 300-second reset |
| Transport A/B | `PER_REQUEST` / `PERSISTENT_EXPERIMENTAL` |
| Ownership | SQLite token and monotonic generation fencing with bounded heartbeat |
| Stop behavior | emergency stop, graceful `STOPPED`, no deadline extension or replay |
| Credential boundary | Windows Credential Manager only, after complete preflight |
| Trading authority | `NONE` |

No R6.2 evidence, protected project, production system, production HTTPS setting, retry/circuit
limit, or certified numerical implementation was modified.
