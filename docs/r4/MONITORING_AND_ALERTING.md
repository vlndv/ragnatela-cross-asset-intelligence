# Monitoring and Alerting

`operational_monitoring.py` deterministically detects collector-not-started, stale heartbeat, provider failures, open gaps, database-integrity failure, mature-outcome backlog and disk-exhaustion risk. Alerts have deterministic IDs, severity, detection time, status and evidence; the collector writer may append them to `operational_alerts`.

Initial delivery is local logs, terminal health and SQLite records only. No email, Telegram or paid notification channel was configured. Authentication failures return a generic response and never expose tokens.
