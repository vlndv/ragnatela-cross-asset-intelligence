# Complete Regression Results

| Validation | Authentic result |
|---|---:|
| R6.5.1 runner tests | 19 passed |
| Focused R6.5.1/R6.5/R6.4 preservation | 83 passed |
| Python 3.11.16 full suite | 381 passed, 1 established intentional skip, 55.97 s |
| Python 3.14.9 full suite | 381 passed, 1 established intentional skip, 51.34 s |
| Numerical Python 3.11 | 74/74, 22.15 s |
| Numerical Python 3.14 | 74/74, 20.97 s |
| Ruff changed paths / format | PASS / PASS |
| compileall 3.11 / 3.14 | PASS / PASS |
| wheel and sdist / Twine | PASS / PASS |
| installed-wheel import | PASS |
| Bandit | no high-severity findings; reviewed subprocess findings are fixed-vector preflight probes |
| dependency audit | no known vulnerabilities |
| detect-secrets changed paths | zero findings |

The sole skip is the established 120-second real-time lease test. No expected numerical fingerprint was changed. Two earlier diagnostic invocations used an unsuitable pytest base directory (inside the repository or an inaccessible shared temp folder); their failures were environmental, retained as diagnostics, and replaced by the successful authoritative runs above.

