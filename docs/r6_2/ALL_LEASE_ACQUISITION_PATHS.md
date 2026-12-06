# All Lease Acquisition Paths

Audited production entry points:

| Entry point | R6.1 behavior | R6.2 behavior |
|---|---|---|
| `CollectorService.run_forever()` | V1 file lease; main-loop renewal | SQLite generation ownership plus bounded supervisor and fenced store |
| `run_r6_qualification()` | V1 file lease; no renewal | SQLite generation ownership plus bounded supervisor and fenced store |
| `run_bounded_endurance()` | V1 file lease; no renewal | SQLite generation ownership plus bounded supervisor and fenced store |
| CLI `observatory-run --once` | direct unfenced writer | acquired generation, supervisor and fenced store |
| supervised qualification collector subprocess | launches `observatory-run` | inherits R6.2 ownership behavior |

The R5.1 supervised crash-recovery probe still reads the compatibility `ProcessLease` mirror to classify legacy evidence. It does not grant database authority. `ProcessLease` remains for legacy tests/evidence parsing but no production collector mutation path uses it.

Offline `analyze`/research writers use `CONTROLLED_OFFLINE_RESEARCH_WRITER` and are rejected if the target database ownership row is `ACTIVE`. API, dashboard and terminal use `READ_ONLY_READER`. Backup can read an active database through a separate read-only connection while a fenced transaction prevents takeover. Restore over an active database is rejected.
