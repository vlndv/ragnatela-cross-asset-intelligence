# R6 Process Recovery

Fresh isolated fixture validation returned `PROCESS_CRASH_RECOVERY_PASS`. The target PID was read
from the dedicated lease before termination; an immediate second collector was rejected; after the
two-second fixture stale boundary a new PID archived the stale lease, restored the same cursor,
retained one observation, rejected its duplicate, served 20 API reads, and stopped gracefully.
SQLite was `ok` before and after. The fixture was explicitly separate from authentic research data.

No unrelated process was terminated. The 24-hour Windows task restart path remains unexecuted.
