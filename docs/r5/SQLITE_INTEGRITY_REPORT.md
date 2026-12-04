# SQLite Integrity Report

Status: `DATABASE_INTEGRITY_PASS`.

Protected R4 source, R4 backup restore, official-source R5 state, R5 backup restore, synthetic
post-crash state, and synthetic restore each returned `PRAGMA integrity_check = ok`. R5 uses one
writer, WAL mode, FULL synchronous writes, read-only reader connections, and SQLite online backup.
No lock failure occurred. No live source database was overwritten during restore.
