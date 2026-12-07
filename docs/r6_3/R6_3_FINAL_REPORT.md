# R6.3 Provider Reliability Final Report

## Final matrix

| Area | Result | Evidence |
|---|---|---|
| Authentic OANDA reconstruction | PASS | Two runs, eight 504 attempts, exact timing/gaps reconstructed read-only |
| Root-cause boundedness | PASS | Gateway-class response established; ultimate component explicitly unresolved |
| HTTP client audit | PASS | Connection, timeout, retry, circuit, cursor and completion paths reviewed |
| Deterministic fault tests | PASS | Seven new tests; full suites 298 passed per Python version |
| Twelve Data capability research | PASS | Official symbol/API/time/credit/licence sources cited |
| Twelve Data zero-cost eligibility | FAIL (provider eligibility gate) | Basic excludes commodity market data |
| Fixture adapter | NOT ADMITTED | Eligibility/access precondition failed; design supplied only |
| Redundancy decision | PASS | Option A now; Option B only after qualification; no failover |
| R6.2 preservation | PASS | Read-only access only; collector/state/evidence untouched |
| Research objective | `R6_3_PROVIDER_RESEARCH_PASS` | Evidence-supported decision reached without prohibited activity |

Twelve Data: `TWELVE_DATA_NOT_ELIGIBLE_AT_ZERO_COST`. OANDA: `OANDA_REMEDIATION_REQUIRED`, retained as primary pending independently validated transport improvement.

## Answers to the final questions

1. **Cause:** Four 504 responses exhausted each collection. The immediate cause is proven; the internal gateway/backend cause is not.
2. **Upstream or client:** Actual HTTP 504 responses arrived before the client timeout, so they were not client timeouts. The originating upstream component is unknown; per-request TLS churn may contribute but is unproven.
3. **Improve OANDA safely:** Yes. Add diagnostics now; fixture-qualify persistent connections and bounded recreation without weakening retry/circuit/acceptance gates.
4. **Free sustainable Twelve Data M5:** No. XAU/USD and XAG/USD exist and 5min is documented, but Basic excludes commodity market data; continuous two-symbol polling would also exceed 800 requests/day.
5. **Compatible semantics:** UTC bar-open timestamps can align. Price semantics do not: OANDA provides broker MBA candles; Twelve Data documents aggregate OHLC without equivalent bid/ask or explicit completion flag.
6. **Resilience:** An independently collected, entitled and qualified secondary could measure/cover provider-specific downtime. No evidence yet proves Twelve Data reliability.
7. **Failover risks:** Hidden provenance changes, discontinuities, false disagreement alarms, licence/credit breaches, completion mismatches and more operational state.
8. **Simplest architecture:** OANDA-only with improved evidence and later persistent-connection qualification.
9. **Credentials/permissions:** No new credential for current recommendation. Twelve Data would require a dedicated API key, paid commodity entitlement, owner acceptance of licence/retention terms and explicit budget.
10. **Owner approval before live secondary test:** Provider/tier, terms and storage rights, expenditure and credit limits, dedicated credential source, exact symbols/endpoints, candidate SHA, isolated roots, run ID/duration, no-trading scope and qualification protocol.

## Decision

Retain OANDA as the primary metals provider and remediate its transport observability first. Do not add or fail over to Twelve Data under the current zero-cost authorization.
