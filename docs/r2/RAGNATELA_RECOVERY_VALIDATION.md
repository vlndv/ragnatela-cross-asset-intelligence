# RAGNATELA Recovery Validation

Automated tests verify:

- exclusive collector lease and active-process rejection;
- explicit stale-lease reconciliation;
- persisted provider cursor after close/reopen;
- duplicate observation idempotency;
- provider failure gap recording and circuit opening;
- online SQLite backup, integrity validation and restore;
- graceful stop-file boundary;
- append-only relationship and graph history;
- pending outcomes do not mature early;
- missing outcomes remain explicitly missing;
- point-in-time playback excludes observations not yet available.

Windows component behavior is tested on the local host. A hidden continuous collector was observed running, accepted a stop-file request between polling cycles, wrote `STOPPED` and released its lease. A real machine reboot and Task Scheduler launch were not performed because startup installation requires owner approval. Therefore `WINDOWS_RESTART_COMPONENT_PASS` is justified; uninterrupted 24/7 coverage is not.

Recovery cannot recreate observations missed during sleep, shutdown, market closure, internet loss or provider outage. Those intervals must be stored as gaps.
