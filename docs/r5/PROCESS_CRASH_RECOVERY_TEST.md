# Process Crash Recovery Test

Status: `PROCESS_CRASH_RECOVERY_PASS` for the isolated synthetic collector.

The validator created a dedicated child, matched the lease PID before force termination, and killed
only that process at `2026-12-04T11:51:32.648679Z`. One committed observation and its cursor existed
before the crash. An immediate restart was rejected. After stale expiry, one restart acquired a new
lease; the observation count stayed one, one replay duplicate was rejected, the cursor matched, and
SQLite remained `ok`. No unrelated process or live research state was touched.
