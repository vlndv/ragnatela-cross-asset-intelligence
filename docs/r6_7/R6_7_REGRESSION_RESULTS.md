# Regression and exact-tree qualification

The executable input tree `5d8564aa458fa99806a9116c7ee689d3b0cb1cb0` was archived before packaging or running the final suites. All 109 source, test and package configuration Git blobs matched the archive byte for byte. The built wheel and sdist each contained the exact 67 runtime source files.

| Exact-tree check | CPython 3.11.16 | CPython 3.14.9 |
| --- | --- | --- |
| Full suite | 638 passed, 1 established skip, 171.77 s | 638 passed, 1 established skip, 164.41 s |
| Numerical certification | 74/74, 51.83 s | 74/74, 49.69 s |
| Targeted ordinary-session security tests and the explicit 120-second test | 45 passed, 141.35 s | 45 passed, 141.63 s |
| Native resource denial subprocess probe | PermissionError mapped to denial, errno 13 | PermissionError mapped to denial, errno 13 |
| Compileall | Passed | Passed |
| Isolated wheel import and both harmless launcher help invocations | Passed | Passed |

Both interpreters used SQLite 3.53.1. The full suite includes frozen deadline, uncertain-write, budget, process ambiguity, graceful shutdown, API, terminal, Market Memory and graph coverage. The established opt-in real-time lease case passed separately in the ordinary-session selection.

Intermediate runs exposed two fragile legacy test setups. The 0.2-second predecessor expiration remained unchanged and the successor fixture was given enough time for child exit. The WAL health test now measures an actual SQLite WAL instead of overwriting an open journal. The synthetic R6 smoke window increased from 0.2 to 1.0 seconds so the read-only samples can run under Windows scheduling. It still requires the same pass classification, backed-up state, valid readers and fixed deadline tolerance. External test data uses an isolated directory outside the repository as the existing data-boundary tests require. No production timing, numerical expectations or deadline constants changed.

Offline wheel and sdist builds and strict Twine passed. An initial PowerShell invocation treated benign build stderr as a terminating error. The final build used captured native output and verified the executable exit code. Raw test and package receipts are hashed in the manifest and remain under ignored local paths.
