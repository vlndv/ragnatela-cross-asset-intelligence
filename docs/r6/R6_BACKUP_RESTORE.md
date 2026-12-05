# R6 Backup and Restore

Classification: `BACKUP_RESTORE_PASS` for smoke and isolated recovery fixtures.

Two database-consistent smoke backups restored only to unused private paths. Both returned SQLite
`ok` and exactly preserved observation, relationship, graph, event, outcome, request and gap counts,
provider cursors and deterministic snapshot fingerprint. Each backup was 471,040 bytes; SHA-256
values were `59e24c95014726bda79e69f2a606533a1ab1fbe8bcf003b46a47ca7ed589bd3c` and
`bc94ffeb851d9adf011f21344e0046c5c271d7da60070ec86c8d32921b09b7c1`.

The active database was never overwritten. Private backups contain licensed market data and are
excluded from Git/publication. Full-run scheduled backups remain unexecuted.
