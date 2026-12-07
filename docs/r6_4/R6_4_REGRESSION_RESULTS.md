# R6.4 Regression Results

| Validation | Result |
|---|---|
| Focused R6.4 transport | PASS — 30 parameterized cases |
| Focused transport/retry/fencing/Market Memory/observatory | PASS — 90 passed, 1 intentional real-time skip |
| Python 3.11.16 full suite | PASS — 328 passed, 1 intentional real-time skip, 49.51 s |
| Python 3.14.9 full suite | PASS — 328 passed, 1 intentional real-time skip, 48.58 s |
| Numerical Python 3.11 | PASS — 74/74, 24.85 s |
| Numerical Python 3.14 | PASS — 74/74, 24.79 s |
| Candidate-path Ruff lint | PASS |
| Candidate-path Ruff format check | PASS |
| `compileall` on src/tests/tools | PASS |
| Wheel and sdist build | PASS |
| Twine check | PASS |
| Isolated wheel install/import | PASS |

The intentional skip is the existing real-time 120-second lease test and is unchanged from the R6.3 baseline. Fixture tests are not live-provider qualification.

An additional repository-wide Ruff inventory was executed and exposed pre-existing lint/format debt across legacy files. It was not mechanically rewritten because such unrelated churn would violate R6.4's isolation. Every changed Python path is clean.
