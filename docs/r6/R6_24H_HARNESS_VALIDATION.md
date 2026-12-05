# R6 24-Hour Harness Validation

Classification: `R6_ENGINEERING_PASS` for the harness; `R6_24H_NOT_EXECUTED` for endurance.

The harness enforces an exact 86,400-second full mode, a separately hashed owner receipt, unique run
identity, frozen configuration fingerprint, absolute isolated roots, exclusive lease, bounded
provider retries/circuit breaker, original deadline persistence, identity-matched resume, emergency
stop marker, periodic atomic checkpoints, loopback authenticated API, concurrent reader probes, all
eight terminal screens, resource/health timelines, zero-cost enforcement, consistent backup/restore,
and final lease release. It rejects a missing/mismatched receipt and cannot silently extend a run.

Automated R6 tests passed duration enforcement, authorization binding, emergency stop, HTTP 429/504
detection, WAL alerting, service identity rejection, demand-start-only Task XML, API authentication
and method denial, terminal lease independence, backup/restore and secret redaction.

Authentic smoke `R6-SMOKE-20261205-A` ran from 02:13:45.385252Z to 02:14:00.446401Z with exactly
15.000 credited seconds and stopped automatically. All frozen smoke gates passed. Its duration is not
credited to the full soak.
