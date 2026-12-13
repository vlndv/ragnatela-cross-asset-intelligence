# Offline baseline qualification

The archived R6.7 executable tree was reconstructed and 109 source, test and package-configuration blobs were checked byte for byte against Git. R6.8 introduced no runtime changes. Both interpreters used SQLite 3.53.1.

| Exact tree check | CPython 3.11.16 | CPython 3.14.9 |
| --- | --- | --- |
| Full suite | 638 passed, 1 established skip, 205.87 s | 638 passed, 1 established skip, 199.85 s |
| Numerical certification | 74/74, 59.29 s | 74/74, 56.90 s |
| Ordinary identity, storage, contention and real-time selection | 95 passed, 151.34 s | 95 passed, 158.31 s |
| Independent opt-in real-time lease inside that selection | 123.121715 s | 123.453087 s |
| Additional real process diagnostic | Recorded in ordinary and restricted tokens | Recorded in ordinary and restricted tokens |
| Exact package imports and harmless console/module help | Passed | Passed |
| Compileall | Passed | Passed |

Strict Twine passed on wheel and sdist. All 67 runtime source members in both artifacts matched the exact tree. The default skip is the separately enabled 120-second test. V7 deadline, budget, uncertainty, simulated credential-admission, state retention, protected repository contracts and golden numerical results remain covered. [Security review](R6_8_SECURITY_AUDIT.md)
