# R6.4 Persistent Transport Design

## Selection

R6.4 selected a separate subclass rather than changing every request path or introducing a pool. This keeps the frozen per-request implementation available, preserves synchronous collection and makes experimental state ownership explicit.

The default constructor path is:

`OandaPracticeCandlesProvider(..., connection_policy=PER_REQUEST)`

The offline candidate path is:

`OandaPracticeCandlesProvider(..., connection_policy=PERSISTENT_EXPERIMENTAL)`

There is no environment-variable or CLI activation. An injected test transport cannot simultaneously request the experimental policy.

## Invariants

1. One transport instance owns at most one underlying connection.
2. The connection is permanently bound to `allowed_host` and the existing path allow-list.
3. Only GET is implemented; redirects are rejected, not followed.
4. One lock admits one request at a time.
5. The body must be fully consumed within two million bytes and match declared `Content-Length` when present.
6. Connection-level ambiguity invalidates the connection.
7. Logical HTTP failure remains visible and does not create a transport retry.
8. Explicit close is terminal and idempotent.

## Resource boundary

The transport owns zero or one connection, zero background workers, one lock and bounded response/header diagnostic fields. The response ceiling remains 2,000,000 bytes. Request blocking retains the existing socket timeout. Recreation frequency is bounded by caller invocations and, in collector use, by the unchanged four-attempt policy. No idle-time eviction is configured in R6.4; an idle peer close is detected on the next request, recorded as a failed attempt, and recreated only on a subsequent authorized attempt.
