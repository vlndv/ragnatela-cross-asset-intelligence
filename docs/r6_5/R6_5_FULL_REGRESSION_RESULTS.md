# R6.5 Full Regression Results

| Validation | Result |
|---|---|
| Focused R6.5/R6.4/R6.3/fencing | 78 passed, 1 established intentional skip |
| Python 3.11.16 complete suite | 362 passed, 1 established intentional skip, 48.21 s |
| Python 3.14.9 complete suite | 362 passed, 1 established intentional skip, 48.27 s |
| Numerical Python 3.11 | 74/74, 21.23 s |
| Numerical Python 3.14 | 74/74, 21.74 s |
| Candidate-path Ruff | PASS |
| Candidate-path format | PASS |
| `compileall` src/tests/tools | PASS |
| Wheel/sdist | PASS |
| Twine | PASS |
| Installed-wheel import/protocol fingerprint | PASS |
| Bandit | PASS |
| Dependency audit | no known vulnerability |
| Secret scan | reviewed PASS |

The first parallel Python 3.14 run failed three pre-existing Windows lease/timing tests. A serial diagnostic rerun isolated one reproducible failure and exposed the stop-marker publication race. After the targeted fix, the three tests passed and the authoritative complete 3.11 and 3.14 suites passed serially. The failed run is retained here as diagnostic evidence, not represented as success.

The one intentional skip is the established 120-second real-time lease test, unchanged from prior baselines. No expected numerical fingerprint was updated.
