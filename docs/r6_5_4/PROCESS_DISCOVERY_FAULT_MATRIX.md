# Process discovery fault matrix

| Condition | Tested result |
|---|---|
| Complete CIM with matching native evidence | Classified with provenance; WMI not called |
| CIM access denied or unavailable, WMI complete | WMI accepted only after independent native agreement |
| Both providers access denied | Partial native evidence retained; mandatory command lines missing; blocked |
| Unknown backend error, empty/malformed response | Blocked without a permissive fallback |
| Provider/native image, time, PID or parent mismatch | Blocked |
| Inconsistent duplicates, exit, entry, PID reuse, changed visibility | Blocked, including a one-FILETIME-tick identity change |
| Later-created or missing parent, cycle, inconsistent redirector arguments/session/home | Blocked |
| Nonstandard image paths, Python 3.11 direct base argv[0] and 3.14 alias | Exact verified chain accepted; contradictory images rejected |
| Recognized unrelated module and BELIAL-like alias with sufficient attestation | Verified non-collector |
| Blank image/argv, inaccessible PowerShell, malformed or truncated argv, opaque Python | Blocked |
| Exact same-root collector, including another run ID or external redirector | Independent collector, blocked |
| Verified other-root collector | Distinct scope, not exempted as a helper |
| Fresh SQLite owner versus released generation | Fresh owner blocks; released generation is not active |
| Process scan followed by simultaneous acquisition | One writer only, loser acquired no fence, cursor and deduplication intact |
| Frozen V4 fixtures | Expected outcomes preserved and alias false positive reproduced |

These are deterministic fixtures unless the real-host report states otherwise.
The installed real-host test positively attested the launcher chains and
negatively verified command-line discovery availability on the target host.
