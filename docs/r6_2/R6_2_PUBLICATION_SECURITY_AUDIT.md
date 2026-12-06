# R6.2 Publication Security Audit

The candidate stage excluded the two recovered owner reports under `docs/r6/`, all private R6.1 evidence, SQLite/WAL/SHM files, logs, authorization receipts, raw OANDA data and build archives.

`detect-secrets 1.5.0` scanned every staged executable-candidate path at `2026-12-06T10:45:12Z` and returned an empty result set. A second scan of the final documentation reported only the deliberately published Git/tree/fingerprint/root-identity SHA values in the candidate identity, invalid receipt draft and manifest. Those findings were reviewed as public digests, not credentials; no token, private key, password or authorization decision was present. `pip-audit` found no known vulnerabilities in the locked test dependency set. Bandit reported zero high-severity issues. Its nine medium reports were pre-existing fixed-fragment SQL construction; table/where fragments are code constants and all values remain parameters. No shell interpolation or public network listener was added.

Daybreak/Codex Security Cloud was not launched: its usage endpoint reported billing-backed scanning unavailable (`credits_exhausted`), and the task prohibits paid services. No scan expenditure was incurred.

Apache-2.0 license metadata, `LICENSE` and `COPYRIGHT.md` remain present. Wheel, sdist and Twine metadata validation passed. No PyPI upload, release tag or deployment occurred.
