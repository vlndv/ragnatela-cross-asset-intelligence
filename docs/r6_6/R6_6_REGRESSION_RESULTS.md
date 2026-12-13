# Regression and packaging receipts

Tests ran against the exact V7 executable tree assembled from Git, with byte-for-byte verification of 103 source and test files. Python versions were CPython 3.11.16 and 3.14.9, each with SQLite 3.53.1. Tests used synthetic roots and no live credentials.

| Check | Python 3.11.16 | Python 3.14.9 |
| --- | --- | --- |
| Full default suite | 594 passed, 1 established skip, 134.85 s | 594 passed, 1 established skip, 131.77 s |
| Numerical certification | 74/74, 38.37 s | 74/74, 35.94 s |
| Established 120-second lease test, run separately | 1 passed in 124.51 s. Owner 16036, contender 29556, 123.323538 s of lease observation. | 1 passed in 124.38 s. Owner 27828, contender 27280, 123.238926 s of lease observation. |
| Frozen host identity tests inside full suite | 50 passed | 50 passed |
| Frozen closure and deadline inside full suite | 73 + 42 passed | 73 + 42 passed |
| Market Memory and API module inside full suite | 19 passed | 19 passed |
| Standalone synthetic review in both Windows contexts | 8 observations ordinary and 8 restricted | 8 observations ordinary and 8 restricted |
| Compileall | Exit 0 | Exit 0 |
| Wheel imports, console and package help | Passed | Passed |

The default skip is the explicit real-time lease test. The first standalone attempt of that test failed before execution because the ordinary token could not inspect pytest's shared default temp path. An isolated `--basetemp` gave the recorded passing results on both interpreters. Separate synthetic diagnostic iterations exposed failed-open SQLite handles that delayed cleanup on Windows. Isolating the expected failure cases in children gave the four completed runs in the receipt folder.

V7 wheel and sdist built offline and both passed strict Twine. The first Twine invocation selected the build folder's generated `.gitignore` along with distributions and was rerun with only the two distributions. Installation used isolated environments and the actual built wheel. Tests did not change expected numerical fingerprints. Build, JUnit, test console, security and package evidence remain under the ignored worktree directory `dist/qualification`. The final manifest records file digests. [Security details](R6_6_SECURITY_AUDIT.md)
