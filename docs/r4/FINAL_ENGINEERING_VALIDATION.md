# Final Engineering Validation

| Check | Result |
|---|---|
| R3 parent commit/tree | exact: `1331074...` / `b2e30c...` |
| Python 3.11 final staged suite | 251 passed in 33.95 s |
| Python 3.14 final staged suite | 251 passed in 31.90 s |
| R3-R10 plus R12 fingerprints | 74 passed in 24.25 s |
| Ruff changed paths | pass |
| Compileall | pass |
| sdist/wheel build | pass, `1.3.0.dev0` |
| Twine metadata | pass |
| Apache-2.0 inclusion | wheel and sdist pass |
| Installed-wheel imports | pass |
| Wheel SHA-256 | `56776b899ac224b0ba2e7f5ccf4775934eae9efc954f6979a63f81eca0fadac9` |
| Sdist SHA-256 | `6a6ad9edc584aa40de67d0044aefc1adfdfb32136d10d10629281b371cf5095b` |
| SQLite/restore integrity | `ok` / `ok`, 254 records |
| Snapshot determinism | pass |
| Concurrent API reads | 20/20 pass; mean 26.581 ms |
| Graceful stop/restart | pass; lease removed, cursors retained |
| Broker mutation / paid inference / paid data | none / none / none |

The original certified numerical modules were not modified. R4 edited observatory/API/terminal boundaries only. Engineering status does not change `NO_DEFENSIBLE_CANDIDATE` or authorize execution.
