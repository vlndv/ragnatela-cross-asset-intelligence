# R6.5.2 Root-Cause Investigation

## Finding

`default_conflict_probe()` in the R6.5.1 candidate created a PowerShell child and placed the
literal strings `ragnatela` and `(observatory-run|qualification-run|live-ab-run)` in that
child's command line. The child then enumerated `Win32_Process`, excluded only the Python
runner PID, and selected any other command line matching both expressions. It therefore
selected itself and returned `24004:powershell.exe` even though no competing collector had
been established.

The preflight response was safe: it stopped before root creation, credential retrieval, or
network activity. The defect was classification specificity, not fail-closed handling.

## Deterministic reconstruction

The exact mechanism was rerun offline with `tools/r6_5_2_process_probe_evidence.py`. The
reproduction runner was PID `16616`, its parent was PID `8748`, and its probe child was PID
`6940`. The child was created at `2026-12-07T16:53:13.2073280Z` from
`C:\windows\System32\WindowsPowerShell\v1.0\powershell.exe`. Its command line contained the
probe's two regex literals and therefore matched its own query.

The original retained output identifies child PID `24004`. Its exited process record is no
longer available, so no unretained original creation timestamp, parent numeric PID, or path is
invented. The fresh reproduction supplies all requested fields and proves the same causal
relationship.

## Ownership findings

- The PowerShell child did not contain an executable RAGNATELA CLI invocation.
- It supplied no `--state-root`, so it did not bind the candidate state root.
- It held no fresh `collector_ownership` generation in the target SQLite database.
- It was classified only because the detector treated search text as collector evidence.

RAGNATELA-related text is no longer evidence of collector ownership. Exact executable command
shape, exact run/root identity, process metadata, and authoritative SQLite ownership are now
evaluated separately.
