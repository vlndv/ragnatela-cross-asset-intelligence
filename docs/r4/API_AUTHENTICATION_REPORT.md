# API Authentication Report

Authentication uses constant-time comparison of a dedicated bearer token supplied outside Git. When a database exists the CLI refuses to serve without a token and refuses to reuse the OANDA token. Logs never record authorization headers or request targets.

Tests prove missing and invalid tokens receive 401, valid tokens receive stable JSON, POST receives 405, and the token is absent from responses. Token expiry is not implemented; rotation/revocation is process-environment replacement plus service restart. This limitation is explicit for local loopback operation.
