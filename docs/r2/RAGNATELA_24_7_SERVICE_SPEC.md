# RAGNATELA 24/7 Service Specification

## Runtime

`ragnatela observatory-run` starts the collector. `--once` performs one recovery-safe cycle. The process obtains an exclusive lease, opens the single-writer database, restores provider cursors, records heartbeat/resource metrics, performs bounded retries and backoff, records gaps, and exits gracefully on SIGINT, SIGTERM or a stop request.

```powershell
ragnatela observatory-run --once
ragnatela observatory-status
ragnatela provider-health
ragnatela observatory-stop
```

The current provider registry is intentionally empty; the service records health but does not fabricate observations.

## Windows

Generate, but do not install, a Task Scheduler definition:

```powershell
ragnatela service-spec --platform windows --executable C:\path\to\ragnatela.exe
```

The definition uses a boot trigger, least privilege, `IgnoreNew` instance policy and bounded restart-on-failure. Installation with Task Scheduler requires a separate owner approval after an operational path/account review. It was not installed in R2.

Windows sleep, shutdown, network loss and provider closure prevent observation. Restart records the discontinuity; it does not pretend coverage was continuous.

## Future Linux/VPS

`ragnatela service-spec --platform linux --executable /path/to/ragnatela` emits a systemd unit with restart-on-failure and hardening. Migration requires copying configuration and a verified SQLite backup/Parquet partitions, setting `RAGNATELA_STATE_ROOT`, restoring secrets outside source control, verifying UTC synchronization and requalifying provider access. No VPS was provisioned.
