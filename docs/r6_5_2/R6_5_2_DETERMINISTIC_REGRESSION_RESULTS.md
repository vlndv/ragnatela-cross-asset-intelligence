# R6.5.2 Deterministic Regression Results

| Gate | Result |
|---|---:|
| Exact conflict-probe and amended runner tests | 39 passed |
| Focused ownership/auth/retry/credential/security/lifecycle set | 152 passed, 1 established skip |
| Python 3.11.16 complete suite | 401 passed, 1 established skip |
| Python 3.14.6 complete suite | 401 passed, 1 established skip |
| R3-R10/R12 numerical fingerprints, Python 3.11 | 74/74 passed |
| R3-R10/R12 numerical fingerprints, Python 3.14 | 74/74 passed |
| Changed-path Ruff and format | passed |
| Compileall, Python 3.11 and 3.14 | passed |
| Wheel and sdist build | passed |
| Twine metadata | passed |
| Isolated Python 3.11 wheel import | passed |

The conflict suite covers current runner only, harmless PowerShell helper, PowerShell executing
a collector, independent same/different roots, active/released SQLite generations, stale PID,
PID reuse, missing command line, inaccessible CIM, ambiguous identity, simultaneous startup,
exit during inspection, the exact original PID-24004 fixture, and legacy preflight behavior.

All provider activity in these tests was synthetic. No live OANDA test ran and no credential
loader was invoked outside the existing synthetic isolation tests.

One diagnostic Python 3.14 full-suite attempt encountered a transient Windows `PermissionError`
while an unchanged R6 heartbeat test read its atomically replaced lease mirror; its other 400
tests passed. A fresh-root authoritative rerun passed `401 + 1 skip`. Python 3.11 passed on its
first definitive-candidate run.
