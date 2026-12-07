# R6.4 Connection Recreation Policy

## Invalidate

The retained connection is closed and marked `RECREATE_REQUIRED` for:

- DNS, refusal or TCP establishment failure;
- TLS handshake or certificate failure;
- socket timeout, reset, broken pipe or remote EOF;
- malformed HTTP status/protocol exception;
- truncated or inconsistent `Content-Length` framing;
- response body exceeding the byte ceiling;
- `Connection: close` or equivalent `will_close` response state;
- explicit shutdown.

## Do not automatically invalidate

A fully consumed, correctly framed HTTP 429/500/502/503/504 response remains an application failure in the ledger. If the peer did not request closure and protocol state is unambiguous, the connection can be reused by the next collector-authorized attempt. This policy avoids treating an HTTP status as proof of a broken TCP/TLS stream.

## Recreate

Recreation occurs only at the start of a later `get` call when no eligible connection exists. It establishes one replacement and increments generation once. It does not send an extra GET, reset a retry counter or change a failed request outcome.

A silently closed idle socket is necessarily ambiguous before use. The first request can fail with `RemoteDisconnected`; that request stays failed. The next application attempt establishes a new connection. The test `test_idle_close_fails_one_attempt_then_next_attempt_recreates` proves this behavior.
