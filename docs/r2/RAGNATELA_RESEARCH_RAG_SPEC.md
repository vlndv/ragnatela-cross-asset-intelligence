# RAGNATELA Deterministic Research Retrieval

R2 implements deterministic SQLite/FTS retrieval and a bounded natural-language parser. It does not implement model-generated RAG.

Supported questions identify known asset aliases, an observed direction and an explicit forward horizon. Python and SQL select point-in-time observations, calculate causal historical conditions, find matured forward values and report sample count, missing outcomes, mean/range/standard error and document references.

Example:

```powershell
ragnatela research --question "When gold rises while DXY also rises, what happened over the following 3 hours?" --as-of 2026-12-01T12:00:00Z
```

Statistics cannot be supplied by a language model. Results are labeled retrospective, descriptive, dependence-sensitive and not transaction-cost or alpha evidence. FTS5 falls back to deterministic `LIKE` search if unavailable. Optional DuckDB queries support one read-only `SELECT`; no vector database or paid inference is required.

Prospective events are separate: eligibility and inputs are frozen immediately, horizons remain `PENDING` until maturity, and missing outcomes remain explicit.
