# Audit storage security

Audit storage requires an existing dedicated directory, resolved outside any detected Git worktree and disjoint from the proposed state and private evidence roots. Windows write authority is scoped to a local fixed volume. The read-only ACL inspection accepts the current user, Local System and built-in Administrators as trusted principals, and rejects other allow entries. The binding captures the directory identity and verifies it again around publication. No permission or service changes are performed.

Denied or unprovable audit access produces an `AUDIT_PERSISTENCE_FAILURE` decision on the diagnostic boundary or a blocking exception in the prospective admission path. No fallback writes into collector state. Audit failure is not sent back into the same store as a new audit event. Failure after consumption still leaves the run consumed, which is conservative for an indeterminate failure.

An operator must retain denial and consumption evidence in the controlled store and review isolated unpublished artifacts after a crash. There is no automatic deletion or retry. Same-account or administrative alteration of trusted directories is outside the operating boundary. Machine-loss archival and an independent tamper-evident log anchor were not qualified.
