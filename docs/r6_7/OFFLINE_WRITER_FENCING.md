# Offline writer fencing

The offline writer and collector compete for the same SQLite write reservation. An offline transaction that entered and checked an unowned database finishes before a concurrent collector acquisition. Once that acquisition commits, an existing offline handle's next transaction sees ACTIVE and fails. The public query handle opens in read-only mode. Toggling its query-only PRAGMA still cannot permit a write against the underlying database.

| Writer or actor | Mutation authority |
| --- | --- |
| Collector run, observations, revisions, provider cursor, provider request evidence, gaps and service state | Fenced `ObservatoryStore.transaction`. Immutable file identity, current token and generation, state and freshness checked within the writer transaction. |
| Market Memory, research documents, calculations, relationships, graph nodes and edges, prospective events and outcomes | Store transaction using the collector fence or isolated offline authority. |
| Offline ingestion, historical replay, analytics, alerts and research tooling | Per-transaction active-ownership check in controlled offline mode. |
| Schema and migration | Same write reservation. Explicit maintenance for advancing old schemas. |
| Acquisition, heartbeat and release | Own transactional authority methods in `ownership.py`. |
| Backup | Stable SQLite snapshot and atomic no-overwrite publication. Writable stores hold their own transaction while capturing it. Read-only backups have authority only over the fresh destination. |
| Restore | Fresh path only. Integrity and ownership manifest verification on the staged copy, retirement of snapshot authority, then atomic publication. |
| HTTPS request journal, checkpoint, stop and evidence | Filesystem resources governed by the run reservation, single state database and existing V7 journal rules. The independent final reports and evidence files do not participate in a SQLite transaction. |
| Intelligence API, terminal and historical queries | Read-only connection. |

Plain SQL issued by unrelated programs that already have unrestricted write access to the database files is outside the application trust boundary. Transaction callbacks are internal trusted code using the connection only for the lifetime of the granted write transaction.
