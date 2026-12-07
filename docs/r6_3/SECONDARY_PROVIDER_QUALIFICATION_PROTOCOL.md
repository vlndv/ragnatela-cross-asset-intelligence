# Secondary Provider Qualification Protocol

Proposed identity: `RAGNATELA_SECONDARY_PROVIDER_QUALIFICATION_V1`. This document authorizes nothing.

## Required owner receipt

Bind a fresh run ID, candidate SHA, isolated state/evidence roots, provider identity, exact symbols/interval, credential source, entitlement and licence decision, request/credit budgets, duration, expenditure ceiling, no-trading authority and UTC start/deadline. Twelve Data requires a separately approved paid entitlement under current pricing; zero-cost authorization is insufficient.

## Stages

1. Offline fixtures: schema, UTC, open-bar exclusion, pagination overlap, malformed data, 429/5xx, deduplication, cursor/fencing and secret tests.
2. Bounded connectivity: owner-approved credential, one request per symbol, confirm entitlement, metadata, M5 availability, timestamps, fields and credit accounting.
3. Short isolated engineering run: validate mechanics only; do not claim reliability.
4. Independent 24-hour qualification: fixed deadline, provider-specific availability, candle coverage, recovery and resource evidence. Do not merge time with any other run.
5. Longer multi-session research if 24/7 reliability is claimed, covering market closure and provider maintenance windows.

## Mandatory gates

- Exact independent provider provenance and zero silent substitution.
- Entitlement/licensing and storage rights approved.
- Completed-candle exclusion proven at interval boundaries.
- No open unexplained gaps, duplicates or cursor regression.
- SQLite integrity, fenced writes, deterministic restore and historical replay.
- Bounded credit consumption below approved minute/day budgets.
- Loopback/read-only API, credential redaction and no execution route.
- Reliability metrics reported without treating price disagreement as incorrectness.

Automatic failover is explicitly out of scope and needs its own protocol.
