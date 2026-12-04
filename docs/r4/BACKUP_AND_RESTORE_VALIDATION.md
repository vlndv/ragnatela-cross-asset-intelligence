# Backup and Restore Validation

SQLite online backup produced a private 770,048-byte post-run file. The final restart-validation backup SHA-256 is `ee8dd86d99e87c273bf2caf6356ffc01defa8b16d694308f7a53247b7da55a9d`.

Restore used a temporary target, ran `PRAGMA integrity_check`, atomically replaced the destination and reopened it read-only. Integrity was `ok` and all 254 observations were present. Backups and restored databases remain outside Git and contain no provider credential.
