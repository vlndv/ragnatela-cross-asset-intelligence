# Authorization and Credential Boundary

The new schema is `RAGNATELA_R6_5_1_OWNER_AUTHORIZATION_V1`. A receipt must exactly bind candidate SHA/tree, V2 fingerprint, run ID, root identities, credential source, routes, query, policies, duration, retry ceiling, stop/recovery policy, USD 0 and no trading authority. Unknown fields fail closed.

The default loader is hard-bound to `WINDOWS_CREDENTIAL_MANAGER:RAGNATELA/OANDA/PRACTICE`; it does not consult a process token. It is called only after authorization, candidate, clock, freshness, ownership-conflict and immutable-protocol checks pass. Tests prove a pending/invalid receipt cannot reach candidate verification and that a missing credential cannot construct a provider or create a database.

No token, authorization header, raw restricted response or account identifier is written to evidence.

