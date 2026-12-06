# Lease Heartbeat Root Cause

The published R6 harness at `ce831898a704099deb6fd8ca0b9b30988d810532` constructs `ProcessLease` in `run_r6_qualification()` and enters it with the observatory store, but the sustained loop contains no `lease.heartbeat()` call. The identical omission existed in `run_bounded_endurance()`. The ordinary `CollectorService.run_forever()` did call `lease.heartbeat()`, but only after a collection cycle and during its between-cycle wait; a provider or processing call blocking longer than 120 seconds could suppress renewal.

`ProcessLease.heartbeat()` read the JSON lease, compared its token, wrote a temporary file and replaced the lease. Stale acquisition separately read the heartbeat, renamed the file and created a successor. There was no common atomic synchronization around read/check/replace, and database mutation methods did not validate the file owner. Therefore V1 violated fresh ownership, atomic takeover and no-stale-owner-write invariants.

R6.1 observed no duplicate writer and no demonstrated split brain. It stopped before exploitation. The defect made split brain possible; the original partial evidence must not be reinterpreted as a duplicate-write incident.

Deterministic reproduction is supported by source audit and the preserved R6.1 run: the lease heartbeat remained unchanged while the collector PID was alive, then crossed the 120-second stale threshold. The immutable public report records the exact partial-run evidence.
