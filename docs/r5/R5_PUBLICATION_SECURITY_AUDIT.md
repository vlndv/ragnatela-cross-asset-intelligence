# R5 Publication Security Audit

Status: PASS for the staged research-branch content.

- Staged path and diff review found no SQLite/database, WAL/SHM, log, packet capture, environment
  file, private-evidence directory, or raw provider payload.
- Credential-pattern scan found no bearer credential, API key, access token, or assigned OANDA
  secret. Code contains only environment-variable names and an ephemeral test token literal.
- Public CSV/JSON contain counts, timestamps, health/resource metrics and fingerprints; no price
  value, bid/ask/candle payload, account identity, provider credential, or Windows account SID.
- No private state/evidence path, live lease token, or process ID is published.
- Wheel/sdist inventories contain source, tests, metadata, README and Apache-2.0 license only.
- Wheel/sdist SHA-256: `e63262c98163231f24bc9e676b388d901962e8b2e3655a7652ffd54f614a6e0c` /
  `e75156b7e4678946bce76ef7e06b1dfe4c79f392817498051c04065947c83e78`.
- No release tag, PyPI publication, main merge, service install, or VPS deployment is authorized.

Private databases, backups, crash state and full validation JSON remain outside the repository.
