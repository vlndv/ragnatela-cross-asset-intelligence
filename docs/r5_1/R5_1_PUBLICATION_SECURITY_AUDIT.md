# R5.1 Publication Security Audit

## Decision

**PUBLICATION_SECURITY_AUDIT_PASS** for the sanitized R5.1 research changes.

This decision authorizes publication only to
`research/r5-1-oanda-credential-endurance`. It does not authorize a merge,
release, service installation, Task Scheduler registration, live collection,
or broker activity.

## Scope and findings

- The Git change set contains no OANDA credential, token fragment, token hash,
  account identifier, Authorization header, or authenticated request log.
- No secret was copied from another project and no protected project was read
  for credential discovery.
- The sole credential-like test value is the literal synthetic fixture
  `SYNTHETIC_TEST_VALUE`; it is not a live secret.
- No `.env` secret file, SQLite database, WAL file, market-data payload,
  Parquet file, runtime log, packet capture, or private execution receipt is
  tracked.
- The private evidence directory and build/install validation directories are
  outside the repository and are not named in the published manifest.
- Documentation contains only presence classifications and safe configuration
  names. It contains no credential prefix, suffix, digest, or Windows vault
  contents.
- The diagnostic output contract exposes only credential presence, source
  type, practice selection, authentication/entitlement outcomes, endpoint
  qualification, an error classification, and a UTC verification timestamp.
- The transport guard permits HTTPS GET requests only to the approved OANDA
  practice host and allow-listed instrument/candle paths, with bounded
  timeouts and response sizes. It rejects order, position, trade, transaction,
  account-state, URL-credential, and mutation routes before transmission.
- No live provider request was made because the approved credential sources
  were empty. Consequently no restricted raw OANDA response can be present.
- Built wheel and sdist metadata passed Twine validation; an isolated wheel
  import and fail-closed provider diagnostic also passed.

## Reproducible publication checks

Run from the repository root before pushing:

```powershell
git diff --check c9d6a328c655c2126f7f18c21f0ea6a17395c51a
git status --short
git diff --name-only c9d6a328c655c2126f7f18c21f0ea6a17395c51a
git grep -n -I -E "Authorization:[[:space:]]*Bearer|Bearer[[:space:]]+[A-Za-z0-9._~-]{16,}"
git ls-files "*.db" "*.sqlite*" "*.wal" "*.parquet" "*.log" ".env"
```

Any unexpected match is a publication blocker and must be investigated without
printing a suspected secret.

## Artifact identities

- Wheel SHA-256: `b5c8903c3e39411ae352c5202d5860ed23d4ffadc2ba508ef021a65e9b1cfc3c`
- Source distribution SHA-256: `08960cd76a4cf2e8a5ffbb95b768036a45072201023b5e55b4c056fc6cd914d0`

The build artifacts remain outside the Git repository and are not published by
this branch push.
