# OANDA Credential Availability Audit

Classification: `CONFIGURATION_NOT_PRESENT` and
`OANDA_CREDENTIAL_CONFIGURATION_BLOCKED`.

R3 and R5 use the same two names: `RAGNATELA_ENABLE_OANDA_PRACTICE` and
`RAGNATELA_OANDA_API_TOKEN`. Git history shows no alternate R3 loader or renamed variable. R3
documents successful practice authentication with the owner's token through process-environment
configuration. R5.1 presence-only checks found the token and enable flag absent from process, user
and machine environment scopes.

The exact RAGNATELA Credential Manager target `RAGNATELA/OANDA/PRACTICE` was queried without
enumeration and was absent. At `2026-12-04T13:15:34.314155Z` the process-environment diagnostic,
and at `2026-12-04T13:15:34.877400Z` the Credential Manager diagnostic, both returned credential
present NO, authentication not attempted and `CONFIGURATION_NOT_PRESENT`.

Confirmed cause: R5/R5.1 had no credential in an approved RAGNATELA configuration. The further
explanation that R3's secret existed only in its originating process environment is consistent with
the evidence but not provable from retained artifacts. No invalid, expired, revoked, rejected,
entitlement or provider-unavailable conclusion is justified because no authenticated R5.1 request
occurred.
