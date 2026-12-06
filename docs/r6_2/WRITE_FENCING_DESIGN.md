# Write Fencing Design

Collector writers open the store with an `OwnershipFence(owner_token, generation, stale_seconds)`. Before every persistent mutation, the store starts `BEGIN IMMEDIATE` and verifies that the authoritative ownership row is `ACTIVE`, matches both fence fields and remains fresh. The mutation and ownership verification commit together.

The guard covers observations, revisions, cursors, provider requests, gaps, relationships, graph nodes and edges, prospective events and outcomes, service state, operational alerts, documents and authoritative checkpoints. A failed check raises `OwnershipLostError` before mutation.

Controlled offline research writers remain available for isolated databases, but they refuse to open a database with an `ACTIVE` collector row. Read-only API and terminal connections use SQLite read-only mode. These modes are explicit so offline utilities cannot bypass fencing on the active collector database.
