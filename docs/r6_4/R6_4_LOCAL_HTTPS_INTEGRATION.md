# R6.4 Local HTTPS Integration

The integration fixture binds `127.0.0.1` only, generates a one-day self-signed certificate and key inside pytest's isolated temporary directory, and configures a client trust context for that exact certificate. It does not alter the Windows certificate store or global TLS behavior.

The server uses HTTP/1.1, explicit `Content-Length`, a scripted response queue and counters for accepted connections, requests and concurrent active handlers. The client asserts hostname checking and `CERT_REQUIRED`. A separate test uses the default untrusted context and confirms `SSLCertVerificationError`.

Scripted integration cases include keep-alive 200 sequences, cross-instrument requests, 504 then 200, repeated status classes, server close, silent idle close, partial body EOF, delayed headers, delayed body and clean recovery. Protocol-level fakes add deterministic malformed status, broken pipe, reset, refusal and DNS-class failures without external network activity.

The fixture creates no background client worker. Server threads are shut down, joined with a five-second bound and asserted dead before temporary certificates are removed.
