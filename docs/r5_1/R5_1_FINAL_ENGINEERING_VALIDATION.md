# R5.1 Final Engineering Validation

| Gate | Result |
| --- | --- |
| OANDA credential/authentication/XAUUSD/XAGUSD | PASS |
| Five-source Candidate-03 elapsed duration | 14,400.573173 seconds; PASS |
| Adapter network recovery | PASS |
| Process crash and stale-lease recovery | PASS |
| Cursor continuity and duplicate prevention | PASS |
| SQLite integrity | `ok` |
| Backup/restore and snapshot equality | PASS |
| Authenticated read-only loopback API | 480 expected results; zero failures |
| Eight-screen projections | 48 samples; zero failures |
| Actual Textual terminal closure independence | PASS |
| Python 3.11.16 | 275 passed |
| Python 3.14.9 | 275 passed |
| R3-R10/R12 numerical certification | 74/74 passed |
| Changed-path Ruff and compile checks | PASS |
| Wheel / sdist build and Twine metadata | PASS |
| Isolated installed-wheel import, schedule validation and provider-check | PASS |
| Broker mutation / expenditure | none / USD 0 |

- Wheel SHA-256: `aa5c8b25289b77d32d38f7b7d361f0f524330afc751b74696f5ce36458939622`.
- Sdist SHA-256: `05597a5c93db8482333bc33b08fec34d7b1ca3fe0d5097d8a66a36015383f24c`.

Publication scans and the final Git identity are recorded in the final manifest and operator
handoff.
