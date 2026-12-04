# RAGNATELA cross-asset intelligence

RAGNATELA is an observer-only, point-in-time cross-asset research package. It
normalizes supplied evidence, aligns observations causally, calculates
deterministic features and descriptive relationships, and produces neutral
cross-asset context. It does not place orders, size positions, authorize entries,
or claim predictive trading value.

The certified numerical boundary is based on RAGNATELA V1 commit
`724618f1e19f45a60302737e26d882350b6ddf67`. The owner declaration was
electronically executed in the authenticated project conversation. Apache-2.0 is
applied to original project material the declarant has authority to license. Board
of Governors source facts retain their separate public-domain treatment and
attribution. The first public commit remains pending exact approval of the final
licensed tree; no commit has yet been pushed to the destination repository.

## Scope

Implemented and source-derived:

- immutable instrument, provenance, observation, snapshot and evidence contracts;
- causal point-in-time alignment with explicit stale, missing and conflict states;
- returns, changes, rolling statistics and volatility-scaled measurements;
- descriptive Pearson association, relative-strength/divergence relationships,
  channel aggregation and neutral regimes;
- supplied-evidence deterministic replay and immutable observer handoff;
- read-only local OANDA XAU/XAG file boundary and supplied Board H.10/H.15 mapping;
- offline health, capability and asset endpoints.
- an R2 local observatory with durable SQLite state, cursors, gap/heartbeat records,
  relationship memory, a temporal relational graph and prospective outcome lifecycle;
- deterministic historical playback and research retrieval;
- an optional eight-screen Textual terminal dashboard;
- optional Parquet export and DuckDB read-only research queries.

Not implemented or qualified:

- qualified live network providers, broker/execution routes, portfolio/risk decisions;
- DXY, SPX, Nasdaq, VIX, MOVE, oil or derived GSR/curve live sources;
- predictive lead-lag claims, causal forecasts, confidence percentages;
- production deployment or trading authorization.

## Installation and offline validation

Python 3.11 or newer is required. Core runtime dependencies are standard-library only.

```powershell
python -m pip install -e ".[test]"
python -B -m pytest -q -p no:cacheprovider
python -m ragnatela health
```

Optional terminal and columnar-storage dependencies:

```powershell
python -m pip install -e ".[dashboard]"
python -m pip install -e ".[storage]"
```

The optional data root must be an absolute path outside this repository:

```text
RAGNATELA_DATA_ROOT=/absolute/path/to/authorized/external/market-data
RAGNATELA_STATE_ROOT=/absolute/path/to/private/observatory-state
```

No credentials are required for offline operation. `.env` is ignored and the
example file contains no secrets.

## Read-only API

Start the loopback-only standard-library WSGI service explicitly:

```powershell
python -m ragnatela serve --host 127.0.0.1 --port 8787
```

Available capability endpoints are `GET /v1/health`, `GET /v1/sources`, and
`GET /v1/assets`. The market-state and analytic endpoint names return explicit
`UNAVAILABLE` until a qualified snapshot is supplied; unsupported projections
return `UNSUPPORTED`. Non-GET methods return `405 READ_ONLY`. There are no order,
position, sizing or execution endpoints.

## Local observatory

The collector and dashboard are independent:

```powershell
ragnatela observatory-run --once
ragnatela observatory-status
ragnatela dashboard
ragnatela observatory-stop
```

Continuous mode is `ragnatela observatory-run`. No live provider is enabled by
default, so an unconfigured service records health without inventing observations.
Automatic startup is not installed by this repository; an owner-reviewed service
definition can be generated with `ragnatela service-spec`.

See `docs/r2/RAGNATELA_TERMINAL_DASHBOARD_GUIDE.md` and
`docs/r2/RAGNATELA_24_7_SERVICE_SPEC.md` for implemented commands and limitations.

## Data and security

No proprietary prices or provider credentials are bundled. OANDA payloads remain
external and read-only. Board fixtures are synthetic/minimal test evidence and do
not establish live-source rights. Raw hashes, availability, evidence authority and
freshness remain separate fields. Sensitive structured fields are recursively
redacted by `ragnatela.security.redact`.

## Scientific status

`RAGNATELA_RESEARCH_ONLY` and `NO_DEFENSIBLE_CANDIDATE`. Engineering tests verify
contracts, determinism, point-in-time behavior and extraction equivalence; they do
not validate forecasting accuracy, causality, profitability or production fitness.
See `docs/SCIENTIFIC_LIMITATIONS.md` and `docs/r2/RAGNATELA_FINAL_VALIDATION.md`.

## License and third-party material

Original RAGNATELA project material covered by the owner's authorization is
licensed under the Apache License, Version 2.0; see `LICENSE`. This does not
relicense independently owned third-party material. Federal Reserve Board facts
used by two minimal historical fixtures are attributed in
`docs/FEDERAL_RESERVE_ATTRIBUTION.md`. Optional installation dependencies and
their separately applicable licenses are summarized in
`docs/THIRD_PARTY_LICENSES.md`.
