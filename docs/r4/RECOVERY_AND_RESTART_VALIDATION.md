# Recovery and Restart Validation

The continuous process was stopped through the stop-file contract, wrote a `STOPPED` heartbeat and removed its exclusive lease. A subsequent one-shot process reopened schema v3 and recovered all provider cursors.

At `2026-12-04T11:08:23.474514Z`, every provider was correctly `RATE_LIMITED`; it made no request, inserted no duplicate and appended no relationship. Existing R3 crash/stale-lease tests remain green, while R4 focused tests retain lease contention and recovery coverage.
