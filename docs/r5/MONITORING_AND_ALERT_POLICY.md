# Monitoring and Alert Policy

Health states are `HEALTHY`, `DEGRADED`, `SOURCE_UNAVAILABLE`, `MARKET_CLOSED`, `STALE`,
`RECOVERING`, `SUSPENDED`, `STOPPED`, and `UNKNOWN`. Process existence alone cannot produce healthy.

Local incidents cover repeated provider failures, stale heartbeat, integrity failure, open gaps,
disk risk, stalled cursors, backup failure, collector/outcome queue backlog, and stopped collector.
One stable incident identity is used per type/scope; repeated samples update evidence rather than
creating storms, absent incidents resolve, and recurrence reopens. Alerts remain local in SQLite and
terminal views. No email, SMS, Telegram, paid notification, or remote mutation was configured.
