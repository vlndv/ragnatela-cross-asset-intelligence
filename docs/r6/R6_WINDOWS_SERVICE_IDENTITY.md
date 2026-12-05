# R6 Windows Service Identity Review

Classification: `WINDOWS_SERVICE_IDENTITY_REVIEW_PASS` and
`WINDOWS_SERVICE_ACCOUNT_NOT_CREATED`.

Use a dedicated non-admin local/domain user, never LocalSystem, LocalService, or NetworkService. It
needs log-on-as-batch-job eligibility; read/execute on the immutable installed package and Python;
modify on dedicated state, log, backup, private-evidence, and private-authorization directories;
loopback TCP access; and outbound HTTPS only to the two qualified provider hosts. It needs no
interactive logon, administrator group, broker execution directory, or access to other projects.

Credential Manager is per-user. After the account is separately approved and created, sign in or
use an owner-controlled secure provisioning procedure under that identity and create only
`RAGNATELA/OANDA/PRACTICE`. Do not copy the current user's vault entry, token, `.env`, or another
project's secret. Re-run `provider-check --provider oanda --read-only` as that identity.

No account, group, credential, or policy was changed by R6.
