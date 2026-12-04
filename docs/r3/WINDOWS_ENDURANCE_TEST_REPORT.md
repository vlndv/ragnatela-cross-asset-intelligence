# Windows Endurance Test Report

This was a bounded supervised lifecycle test, not a soak qualification.

- final continuous start: 2026-12-04T01:36:00.742175Z;
- graceful stopped heartbeat: 2026-12-04T01:37:21.865560Z;
- elapsed: 81.123385 seconds;
- process CPU: 0.59375 seconds;
- working set: 37,011,456 bytes;
- SQLite size: 458,752 bytes;
- queue backlog: 0;
- failed collection runs: 0;
- pending outcomes: 0.

Across the broader supervised qualification, the request window was 535.724 seconds. Twelve GETs transferred 137,225 bytes, all returned 200 and all cost USD 0. The persisted cursor admitted one new completed candle per metal when it appeared and rejected unchanged pages. Duplicate count remained zero.

A separate crash trial terminated only the verified Python PID recorded by a dedicated test lease. After the configured three-second stale interval, the next continuous start archived `collector.lease.json.stale.1796348305`, acquired a new lease and stopped cleanly. This validates reconciliation mechanics, not uninterrupted data coverage.

Classification: `WINDOWS_BOUNDED_RECOVERY_PASS`, `NOT_24_7_SOAK_QUALIFIED`.
