# Deadline fault matrix

The executable assertions are in tests/test_r6_5_5_closure.py. Actual
per-case disposition and both interpreter runs are in
[observed-case-results.json](observed-case-results.json). Transport cases
exercise both arms unless a case is explicitly run-level. Loopback is real
certificate-verified HTTPS to the local fixture. All other write faults are
injected and none contacted OANDA.

| Required cases | Test family | Disposition checked |
|---|---|---|
| 1–3. Start, midpoint, last quarter-second | open_midpoint_last_fraction | One write and one charge at 0, 900 or 1799.75 |
| 4–7. TCP, TLS, journal and replacement setup crossing | definite_non_send, verified_loopback | NOT_SENT with no new GET or charge. A TCP crossing does not proceed to TLS. |
| 8. Retry backoff crossing | http_failure_preserves_written_charge_retry_cannot_cross, deadline_clips_backoff | Original 503 remains charged. The runner clips the backoff and admits no new attempt. |
| 9. Exactly 1800 | definite_non_send, arm_intent_sync_crossing | No TLS write and no new SQLite collection row after crossed arm intent. |
| 10–11. Precheck-to-call race and late native return | uncertainty_stops_without_replay | Synthetic send may begin late or return late. Both are uncertain and charged. |
| 12. Partial TLS call within the window | partial_continues_before_cutoff | Remainder is written after another check. One completed local GET counts once. |
| 13–17. Partial cross, readiness timeout, EOF, reset and unexpected exception | uncertainty_stops_without_replay | No further write after uncertainty and both transport paths invalidate or close. |
| 18–21. Process exit after reserve, write entry or local completion and recovery | abrupt_child_exit_preserves_charges, restart_v7 | Exit 73 recorded. A missing terminal is charged uncertainty. A synced completion remains WRITTEN. |
| 22. Emergency stop during a native write | shutdown_recorder, uncertainty_stops_without_replay | OwnerStop cause with uncertain transmission disposition. No new GET follows. |
| 23–24. Charge 480 and rejected 481 | charge_480_and_refuse_481 | Exactly 480 write entries and no 481st reservation. |
| 25–26. Reuse and recreation immediately before cutoff | near_cutoff_connection_lifecycle, verified_loopback | Two writes with expected one reused or two new connections. |
| 27. No hidden retry | uncertainty_stops_without_replay, failed_write_confirmation | Further admission blocked after uncertainty or failed journal sync. |
| 28. No cursor movement from unconfirmed observations | first_parsed_candle_not_committed, shutdown_recorder | One candle parsed in an incomplete arm, zero observation commits and no cursor advance. |
| 29–31. Fenced STOPPED, release and final manifest | shutdown_recorder, ownership_loss_cannot_commit_or_release_successor | Both closes before final evidence and STOPPED, then release. Manifest hashes verify. Stale generation cannot release successor. |
| 32. Correct failure classification | uncertainty_stops_without_replay, verified_loopback, restart_v7, shutdown_recorder | Deadline, owner stop, uncertainty, determinate HTTP 503, abrupt interruption and ownership loss remain distinct in the appropriate records. |

The response-crossing loopback case had one server GET and one durable local
WRITTEN record even though the next client response-read boundary timed out.
This is evidence that response status or failure cannot retroactively change
write accounting.
