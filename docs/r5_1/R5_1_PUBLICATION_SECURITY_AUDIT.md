# R5.1 Publication Security Audit

## Decision

`PUBLICATION_SECURITY_AUDIT_PASS` for publication only to
`research/r5-1-oanda-credential-endurance`.

## Sanitization findings

- No OANDA token, token fragment/hash, Authorization value, account identifier, vault content,
  username or authenticated request header is tracked.
- No secret was copied from another project. Protected trading projects were not read for secrets
  or modified.
- No SQLite database, WAL, backup, raw OANDA/Federal Reserve payload, Parquet file, runtime log,
  packet capture, private evidence path, Windows account detail, lease token or process-ID column is
  published.
- Public CSV/JSON contain only timestamps, counts, classifications, resource/latency metrics,
  sanitized source coverage and deterministic research fingerprints.
- The sole credential-like fixture is the explicitly synthetic `SYNTHETIC_TEST_VALUE` used by
  redaction tests.
- Private runtime evidence and package validation environments remain outside the repository.
- The public request evidence discloses only endpoint class, aggregate status/count and HTTP 504
  classification; it contains no raw response or market price.
- Source transport permits only verified HTTPS GET requests to the practice candle host/paths and
  Federal Reserve DDP paths. No broker mutation route exists.
- Wheel and sdist passed metadata checks and remain outside Git.

## Reproducible final checks

The staged index was checked for whitespace errors, secret-bearing Bearer additions, private path
names, prohibited binary/data extensions and exact agreement with `files_changed.txt`. JSON and CSV
artifacts parsed successfully. Any future unexpected match is a publication blocker.

## Artifact identities

- Wheel SHA-256: `aa5c8b25289b77d32d38f7b7d361f0f524330afc751b74696f5ce36458939622`.
- Source distribution SHA-256:
  `05597a5c93db8482333bc33b08fec34d7b1ca3fe0d5097d8a66a36015383f24c`.

This audit does not authorize a merge, release, PyPI upload, Windows account/task creation or
unattended execution.
