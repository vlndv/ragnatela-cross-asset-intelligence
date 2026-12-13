# Process discovery dependency matrix

| Source surface | Current decision or evidence | Invariant or dependency |
| --- | --- | --- |
| `process_conflicts.py`, `parse_collector_command`, `classify_conflicts`, `probe_conflicts` | Historical command extraction, same-root competitor and legacy process/lease assessments | Early conflict and evidence for A, I and L. Legacy policy remains unchanged. |
| `process_conflicts.py`, `_sqlite_assessment` | Blocks fresh authoritative owner and recognized unreadable, unknown or contradictory state. Reports stale generation and possible PID reuse. | A, E and L. SQLite status is separable from process enumeration. |
| `process_conflicts_v4.py`, `_metadata`, `_parent`, `_self_chain`, `classify_conflicts_v4` | Exact console, module and PowerShell command recognition, image identity, redirector, ancestry and creation ordering | J and L for launcher proof. Handoff must account for current-run provenance. |
| `process_conflicts_v5.py`, `_external_argv`, `_described_python_entry`, `classify_conflicts_v5` | Self and helper proof, external application identity, rejection of ambiguous and genuine same-root collector evidence | A, I, J and L for launch policy. Does not grant a generation. |
| `windows_process_discovery.py`, `_provider`, `native_processes`, `_reconcile`, `discover_windows_v5` | Native/provider image, session, creation and ancestry metadata. Native snapshots bracket backend enumeration. Typed discovery fallback retains the condition. | Fail-closed host attestation via L. Neither process presence nor PID proves database authority. |
| `r6_5_1_runner.py`, `_check_process_conflicts`, `preflight`, `resume_preflight` | Mandatory fresh and recovery gate before credentials. Protocol identifies probe policy. | A, I, J and L. A change requires an explicit protocol and evidence for equivalent enforcement. |
| `ownership.py`, acquire/renew/release and supervisor | Atomically verifies the row and assigns generations. Heartbeat freshness drives stale takeover without PID liveness. | A–G. Does not call global discovery. |
| `observatory_storage.py`, `_process_exists`, status paths | Reports possible owner liveness in status using the recorded PID and database heartbeat. | Operator diagnosis. PID liveness alone cannot authorize a write or takeover. |
| `supervised_qualification.py` | Historical supervisor checks its explicit child PID, mirror, heartbeat and recovery before controlled child shutdown/crash tests. | Target attribution and historical supervision. Independent of V7 global enumeration and remains unchanged. |
| `observatory_service.py`, `endurance.py`, `r6_endurance.py` | Legacy stop markers, lease evidence and supervision. Endurance may bind its own loopback API after opening state. | I and G require resource-scoped enforcement. A process sweep does not reserve these resources. |
| `cli.py`, `api.py` | Separate WSGI server binds an endpoint and opens Market Memory read-only. | I. OS listener bind covers the endpoint independently of SQLite. The general server was not qualified for a new exclusive-socket policy. |

Process evidence directly serves exact launcher proof and early conflict visibility. Database ownership, expiration and stale takeover have their own enforceable mechanism. Authorization, allowed routes, bounded execution and listener binding use separate controls.
