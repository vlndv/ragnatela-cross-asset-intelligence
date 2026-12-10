# R6.5.4 local security audit

- Bandit reported zero medium/high findings on the candidate paths. Full source
  reported zero high findings and the same nine pre-existing B608 SQL-construction
  findings on unchanged paths.
- The source secret scan found no credentials. Public artifact and identity
  digests were reviewed as data, not credentials.
- The local dependency audit replay covered all 14 external dependency versions.
  No active advisory appeared in the cached PyPI snapshot dated
  2026-12-07T16:59:16Z. This is not a fresh online advisory claim.
- Supported production discovery uses a fixed command vector and namespace,
  a bounded shell helper, documented read-only native calls, and no
  PROCESS_VM_READ access, debug privileges, token adjustments or external
  runtime dependency.
- No output of the production audit API includes raw command arguments. The
  Windows help diagnostic uses a version-dependent native argument query only
  for its own controlled children and is excluded from the wheel's runtime path.
- No credential access, network request to OANDA, paid service, account
  operation, Windows policy change or production activation occurred.

An unresolved mandatory field, PID race or backend disagreement is a blocker,
not a reason to accept incomplete evidence.
