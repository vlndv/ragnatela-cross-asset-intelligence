# OANDA Credential Configuration Contract

RAGNATELA now accepts exactly one explicitly selected source:

- `PROCESS_ENVIRONMENT`: existing `RAGNATELA_OANDA_API_TOKEN` behavior.
- `WINDOWS_CREDENTIAL_MANAGER`: one generic target,
  `RAGNATELA/OANDA/PRACTICE`.

Selection uses `RAGNATELA_OANDA_CREDENTIAL_SOURCE`. There is no automatic fallback or enumeration.
Credential Manager targets must begin `RAGNATELA/`. Values with surrounding whitespace, newlines or
NUL fail closed. Secret material is repr-hidden, held only for provider construction and never
stored in Market Memory.

The practice adapter pins `api-fxpractice.oanda.com` and the two instrument-candle paths. There is no
production-host fallback. Missing configuration blocks provider construction.
