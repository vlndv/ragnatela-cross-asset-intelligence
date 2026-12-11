# Recovery and fencing validation

The candidate receipts in [observed-case-results.json](observed-case-results.json)
contain the actual independent process-exit, synthetic restart and ownership
takeover outcomes. No test used the proposed live run roots.

- Child exits after reservation and after entering a simulated write left
  RESERVED entries. Both were restored as charged uncertainty and rejected
  further admission. An exit after durable local completion left WRITTEN
  and one charge, even though no response was read.
- A restart with a determinate terminal skipped the interrupted arm. It
  continued in a new fenced generation at the original monotonic cutoff.
  Unresolved write state, an inconsistent journal anchor and a different
  boot marker were denied before synthetic credential retrieval on restart.
- A synthetic successor acquired generation 2 while an old request awaited
  its response. The stale writer could not commit its request ledger, persist
  STOPPED, or release generation 2 or its lease mirror. The successor cursor
  remained readable, and an independent OWNERSHIP_LOST receipt was recorded.
- Normal shutdown persists FINALIZING_NO_RESUME before the terminal
  service transaction. A crash cannot be represented as a successful
  shutdown. Recovery refuses both that marker and a durable STOPPED.

The reconciled V5 Windows classifier is preserved, with exact registration
of the V7 command. The existing CIM/explicit fallback, redirector, ancestry,
creation-time and ambiguous-process checks were exercised offline. The
V7-specific synthetic chain classified the current worker as self and the
independent same-root contender as a conflict. Actual ordinary-session V7
live process-discovery preflight was **not executed** or qualified.
