# SQLite ownership preservation

The ownership and storage implementation files were unchanged, including the
atomic acquisition transaction, bounded heartbeat, generation-based persistence
checks, stale-owner writes, old-owner release, stale takeover and graceful STOPPED
and crash reconciliation. The process gate is supplementary and cannot authorize
a database write.

Synthetic V5 tests exercised fresh active and released generations and a race
between a clean process classification and two late acquisitions. There was
one ownership winner, the loser acquired no write fence, one observation remained
after deduplication, the cursor belonged to the winner, and integrity was OK.
The existing independent-process and stale-owner regressions also passed on
both Python versions. No live collector was used to obtain these results.
