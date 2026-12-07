# Shutdown and Recovery Tests

SIGINT/SIGTERM and the owner stop file stop new scheduled work. Deadline and clock failures stop GET admission. Normal termination records `STOP_REQUESTED`, `FINAL_CHECKPOINT`, then `STOPPED`, closes both transports and releases ownership.

An arm is checkpointed as `IN_PROGRESS` before its first possible GET. On explicit `--resume`, that arm becomes `INTERRUPTED_NO_REPLAY`; it is never resent. Completed arms are skipped, budget sequence is restored, receipt digest is revalidated and the original deadline is retained. The recovery fixture restored one prior GET, skipped the uncertain arm, executed only the remaining 118 synthetic GETs and classified the result interrupted rather than successful.

Resume is rejected for a completed run, altered receipt, altered checkpoint, conflicting process or changed candidate.

