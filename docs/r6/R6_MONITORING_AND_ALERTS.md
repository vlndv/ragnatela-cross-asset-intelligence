# R6 Monitoring and Alerts

Local-only monitoring covers stopped/stale heartbeat, repeated provider failure, open gaps, SQLite
integrity, mature-outcome backlog, collector queue capacity, stalled cursors, low disk, missing/stale
backup, WAL growth above 134,217,728 bytes and optional database-growth ceiling. Alerts are
deduplicated while open and resolved when absent.

The smoke produced eight `HEALTHY` samples and zero alerts, matching zero failed runs, zero open gaps,
zero queue backlog, SQLite `ok`, sufficient disk and max WAL 3,081,792 bytes. Tests verified stale
heartbeat, gap, cursor, backup, disk, queue, integrity, alert deduplication/resolution, and WAL alerts.
No paid or external notification provider and no Telegram message was used.
