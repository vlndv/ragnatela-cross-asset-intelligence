# R6.5.2 Process-Tree Evidence

## Offline reproduction snapshot

| Field | Evidence |
|---|---|
| Python runner PID | `16616` |
| Python parent PID | `8748` |
| PowerShell probe PID | `6940` |
| Probe parent PID | `16616` |
| Creation time | `2026-12-07T16:53:13.2073280Z` |
| Image | `powershell.exe` |
| Executable path | `C:\windows\System32\WindowsPowerShell\v1.0\powershell.exe` |
| Collector command | none |
| State-root binding | none |
| Active SQLite generation | none |
| Credential access | none |
| Network activity | none |

The reproduced command line was PowerShell `-NoProfile -NonInteractive -Command` followed by
the original `Get-CimInstance Win32_Process` filter. The filter text itself contained
`-match 'ragnatela'` and `-match '(observatory-run|qualification-run|live-ab-run)'`.

The legacy predicate returned exactly the probe child. The V3 parser returned no collector
command and classified it as `LAUNCHER_HELPER`. The exact original fixture retains PID `24004`
and is covered by `test_exact_original_false_positive_fixture_is_reproduced_then_corrected`.
