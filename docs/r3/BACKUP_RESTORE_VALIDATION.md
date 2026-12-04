# Backup and Restore Validation

SQLite online backup produced an integrity-checked checkpoint. Restore into a fresh external state directory returned `ok`, 153 observations and eight provider-request records, exactly matching the source at that checkpoint. Three later observations were collected after the backup and are intentionally absent from it.

Credentials are process environment values and are not present in SQLite, Parquet, logs or backups. Backup and restore paths are operator-controlled and outside the public repository.
