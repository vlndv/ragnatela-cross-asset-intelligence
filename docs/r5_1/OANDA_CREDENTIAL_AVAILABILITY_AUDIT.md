# OANDA Credential Availability Audit

## Confirmed history

R3 used `RAGNATELA_OANDA_API_TOKEN` in its originating process environment. During the first R5.1
audit the process, user and machine environments and exact Credential Manager target were empty.
That absence was confirmed; the historical explanation that R3's value was process-scoped remains
probable but cannot be proven retrospectively.

The owner subsequently provisioned the existing authorized practice credential into the exact
RAGNATELA generic target `RAGNATELA/OANDA/PRACTICE`. RAGNATELA selected it explicitly through
`WINDOWS_CREDENTIAL_MANAGER`; it performed no target enumeration or fallback search.

## Final classification

- `OANDA_CREDENTIAL_CONFIGURATION_PASS`
- `OANDA_AUTHENTICATION_PASS`
- `OANDA_READ_ONLY_MARKET_DATA_QUALIFIED`

No secret was copied from another project, displayed, hashed for evidence, written to SQLite or
committed. No protected project was inspected for credentials.
