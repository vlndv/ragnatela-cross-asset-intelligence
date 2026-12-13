# Storage bootstrap authority

| Mode | Initialization and persistent mutations |
| --- | --- |
| Read-only SQLite | Open an existing database with URI `mode=ro`. No schema setup. Public store queries use a read-only handle even when the store also has a private writer. |
| Collector fenced writer | Bind an existing local database and enter `BEGIN IMMEDIATE`. Verify the fence before schema inspection or writes. Initial schema creation is allowed after valid ownership. An older schema requires maintenance. |
| Controlled offline research writer | Use isolated research databases. Both bootstrap and each mutation check the authoritative row in that write transaction. An ACTIVE row blocks. |
| Explicit maintenance | `ObservatoryStore.open_maintenance` requires an existing database and runs initialization or migration while the offline authority check is held. ACTIVE or contradictory authority blocks before migration. |

Connection options such as foreign key enforcement and synchronous mode are connection-local. WAL mode is initialized in a private new file before exclusive publication. An ordinary open never switches the journal mode of an existing database. Static DDL executes statement by statement inside the authorized transaction. Python's `executescript` implicit commit is avoided. Existing current schema returns without refreshing FTS metadata. Missing or unsupported schema metadata fails closed. An interrupted transaction rolls back the DDL and schema version together.

A read-only WAL connection may participate in SQLite's shared-memory and sidecar handling. The no-write guarantee concerns application commit, schema and data on the database. The test checks stable database bytes and observes SQLite's data version across failed reopen and maintenance attempts. [SQLite transactions](https://sqlite.org/lang_transaction.html) · [SQLite read-only WAL behavior](https://sqlite.org/wal.html#read_only_databases)
