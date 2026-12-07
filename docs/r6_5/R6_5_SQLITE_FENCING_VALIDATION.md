# R6.5 SQLite Fencing Validation

The future experiment uses fresh, distinct research state. It must not open R6.2 state or share an active lease. Each arm keeps separate cursor/observation evidence; coordinator execution is sequential.

R6.5 did not change ownership tokens, generation verification, stale takeover, transaction fencing or cursor commit order. The complete R6.2 fencing suite remains in both full regressions; the focused preservation run passed 78 tests plus the established intentional real-time skip.

R6.5 discovered and fixed a startup ordering race: stale stop cleanup previously occurred after ownership publication. An owner stop written as soon as the lease appeared could be deleted. Cleanup now occurs before `CollectorOwnership` enters and publishes the lease. A deterministic test observes that the marker is absent at acquisition and verifies clean thread exit.

Crash reconciliation accepts only a matching immutable deadline, request count at or below 480 and unique contiguous completed blocks. It resumes at the next block; it cannot extend the deadline, repeat completed blocks or reset budget. Ownership loss, evidence write failure or non-fresh roots stop the future experiment.

Observation insert idempotence, durable cursor order, Market Memory visibility and graph provenance are unchanged and covered by full regression plus 74/74 numerical certification.
