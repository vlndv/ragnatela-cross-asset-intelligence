# Publication Security Audit

The candidate contains source, tests and public documentation only. Targeted scans found no API key, bearer token, private key, password, private absolute user path, SQLite database, Parquet file, archive, provider payload, signed declaration or private evidence package.

The exact staged index is scanned again before commit. `.gitignore` excludes `.env`, state, logs, databases via state directories, build artifacts and private evidence. The public API example contains placeholders only. Runtime credentials remain process environment values and never enter responses or request logs.

`gitleaks` was unavailable locally. A cloud Daybreak scan was not launched because this phase expressly prohibits paid inference and permits USD 0 expenditure. Compensating controls were Ruff, the 251-test security/regression suite, targeted high-risk regex searches, binary/data-extension inventory, staged diff inspection, Git history reconciliation and an exact staged-file review.

Added code is owner-authorized Apache-2.0 project material and uses only the Python standard library at runtime. No provider SDK or copied third-party implementation was added. Raw OANDA observations and the private operational database remain outside Git.
