# R6 Windows ACL Review

Classification: review complete; ACL changes not authorized and not performed.

Owner-controlled target ACLs:

- Package/Python: Administrators and deployment owner modify; RAGNATELA identity read/execute.
- State/log/backup/private-evidence: RAGNATELA identity and Administrators modify; inheritance from
  broad user groups removed only after explicit approval.
- Authorization receipt: RAGNATELA identity read, owner/admin modify; never public evidence.
- Credential target: provisioned in the dedicated identity's own vault.

Before applying ACLs, resolve every absolute path, inspect `Get-Acl`, preserve recovery access, apply
to a staging root, and verify read/write/deny behavior under the dedicated identity. Do not grant
write access to source, executable, or other project trees. No `icacls`, `Set-Acl`, account creation,
or group modification ran during R6.
