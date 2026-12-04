# Intelligence API Specification

Default binding is loopback through `ServiceConfig`. `/v1/health` is public; all database-backed routes require `Authorization: Bearer <RAGNATELA_API_TOKEN>`.

Operational GET routes:

- `/v1/sources`, `/v1/assets`;
- `/v1/intelligence/latest`;
- `/v1/intelligence/snapshot?valid_as_of=...&known_at=...`;
- `/v1/market-memory/observations` with bounded filters and pagination;
- `/v1/relationships`, `/v1/graph/snapshot`, `/v1/events`;
- `/v1/research/outcomes`, `/v1/research/evidence?q=...`.

Non-GET methods return 405. Query strings are capped at 4,096 bytes, result pages at 500, serialized responses at 2,000,000 bytes, and the in-process default rate at 120 requests per minute per remote address. Dates require offsets. Errors disclose classifications, not filesystem paths or exception internals.

Token rotation: generate a new dedicated random value outside Git, stop the API, replace `RAGNATELA_API_TOKEN` in the process secret environment, and restart. Never reuse `RAGNATELA_OANDA_API_TOKEN`.
