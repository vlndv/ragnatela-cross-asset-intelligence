# R6.3 Regression Results

Executed on 2026-12-07 with isolated pytest base directories.

| Validation | Result |
|---|---|
| Python 3.11.16 full regression | PASS — 298 passed, 1 intentional real-time skip, 31.89 s |
| Python 3.14.9 full regression | PASS — 298 passed, 1 intentional real-time skip, 36.53 s |
| Python 3.11 numerical R3–R10/R12 | PASS — 74/74, 19.80 s |
| Python 3.14 numerical R3–R10/R12 | PASS — 74/74, 31.39 s |
| R6.3 provider reliability tests | PASS — 7/7 |
| Existing R6.2 ownership/fencing tests | Included in both full suites; PASS, real 120-second test intentionally skipped |
| Ruff on changed Python paths | PASS |
| `compileall` on `src`, `tests`, `tools` | PASS |
| Wheel and sdist build | PASS |
| Twine artifact validation | PASS |
| Isolated installed-wheel import | PASS |

R6.3 tests cover one and three transient 504s, four-attempt exhaustion, consecutive exhausted collections, circuit opening/reset, recovery, gap closure, duplicate prevention, cursor non-advancement on injected persistence failure, and safe diagnostic redaction. The established R6.2 suite retains clean shutdown, ownership release, stale-writer rejection and backup/fencing coverage.

The initial direct Python 3.14 invocation reported `No module named pytest`; it was an environment setup failure. The authoritative 3.14 results used `uv run --isolated` with the declared pytest/dashboard dependencies and did not alter the active 3.11 environment.
