# Database Fencing Validation

`ObservatoryStore.transaction()` now starts `BEGIN IMMEDIATE` and verifies active state, owner ID, secret token, generation and heartbeat freshness before yielding the connection. Every collector-owned mutator routes through that transaction, including provider requests/runs, observations/revisions, cursors, gaps, relationships, graph nodes/edges, prospective events/outcomes, service state, research documents and operational alerts.

An active collector database rejects `CONTROLLED_OFFLINE_RESEARCH_WRITER` and in-place restore. API and terminal connections remain read-only. Backup uses a separate read-only connection while a fenced writer transaction blocks ownership transition.

Static audit found no remaining direct commit in a persistent mutation path outside transaction initialization/commit control. Controlled takeover tests preserved counts, prevented duplicate observations and retained cursor monotonicity.
