# R6.5.4 regression results

| Gate | Actual result |
|---|---|
| New V5 deterministic cases | 50 |
| V5 focused set with prior launch/conflict/runner fixtures | 117 passed |
| Complete Python 3.11.16 | 479 passed, 1 established real-time lease skip, 70.56 s |
| Complete Python 3.14.9 | 479 passed, 1 established real-time lease skip, 69.10 s |
| Numerical Python 3.11.16 | 74/74, 27.55 s |
| Numerical Python 3.14.9 | 74/74, 28.60 s |
| Changed-path Ruff and formatting | 9 candidate Python paths, passed |
| Compileall | Both versions passed for src, tests and tools |
| Offline wheel and sdist build, strict Twine validation | Both distributions passed |
| Installed wheel on both versions | Imports and four help-only launch samples passed |
| Packaged source comparison | All 61 Python modules matched the candidate Git blobs after Windows newline normalization |

The complete suites include SQLite fencing and ownership races, receipt isolation,
request budget and immutable deadline protection, retry/circuit limits, and all
existing numerical assertions. No expected numerical fingerprint changed.
