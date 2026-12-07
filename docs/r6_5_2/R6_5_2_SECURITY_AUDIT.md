# R6.5.2 Security Audit

- Changed-path Bandit at medium/high severity: no findings.
- Full-source Bandit: zero high findings; nine pre-existing reviewed medium SQL-construction
  warnings outside the R6.5.2 changed paths.
- Dependency audit: no known vulnerabilities; the local unpublished project is naturally not
  present in the public advisory index.
- Detect-secrets on all changed paths: zero findings.
- Structured CIM discovery uses a fixed absolute PowerShell path, fixed arguments, timeout,
  captured output and no credential material.
- SQLite ownership inspection opens the exact candidate database in URI read-only mode.
- Discovery errors, inaccessible collector-capable process identity, invalid SQLite state and
  missing root identity fail closed.
- The old V2 receipt and timestamp `2026-12-07T16:26:17.1982942Z` fail the V3 schema/protocol
  gate and cannot authorize the amended executable.

No live endpoint, credential store, production configuration, or private evidence root was
accessed during this engineering qualification.
