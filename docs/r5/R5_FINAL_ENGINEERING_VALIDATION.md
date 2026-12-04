# R5 Final Engineering Validation

| Check | Result |
|---|---|
| R4 parent commit/tree | exact: `3f53b567c6019104c4f04a4197ba4a5cb2acdff5` / `08a7f6ed64f0a19502a58805fe6c592b6cfbe631` |
| Remote protected main | unchanged: `5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7` |
| Pre-live committed R5 source/tree | `f80d6bd334dcc9b9cd7a8ee0e06cf46fc3fdd36c` / `b656de1da3840057086feb9c1127191575a2be8d` |
| Python 3.11.16 final suite | 262 passed in 40.88 s |
| Python 3.14.6 final suite | 262 passed in 42.79 s |
| Original baseline | 251/251 passed on each interpreter before changes |
| R3-R10 plus R12 fingerprints | 74 passed in 28.28 s |
| Changed-path Ruff / compileall | pass / pass |
| sdist and wheel | pass, version `1.4.0.dev0` |
| Twine metadata | pass |
| Clean-wheel import | pass on Python 3.11.16 |
| Wheel SHA-256 | `e63262c98163231f24bc9e676b388d901962e8b2e3655a7652ffd54f614a6e0c` |
| Sdist SHA-256 | `e75156b7e4678946bce76ef7e06b1dfe4c79f392817498051c04065947c83e78` |
| Apache-2.0 in artifacts | present in wheel and sdist |
| Protected R4 SQLite/restore | `ok` / `ok`, 254 observations |
| R5 live SQLite/restore | `ok` / `ok`, 55 observations |
| Crash/lease/cursor/duplicate recovery | pass / pass / pass / pass (synthetic isolated fixture) |
| Concurrent API/dashboard readers | 20/20 API; all eight dashboard screens |
| Broker mutation / paid service | none / none |

The corrected operational paths close provider outage gaps after recovery; no analytical calculation
or frozen numerical module changed. Full four-hour and 24-hour qualification remain incomplete.
