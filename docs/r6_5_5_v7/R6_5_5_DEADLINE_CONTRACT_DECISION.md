# Owner-approved engineering boundary

The R6.5.5 closure adopts a bounded **application-level** transmission cutoff.
The decision authorizes isolated engineering and research-only publication
after qualification. It does not authorize access to OANDA credentials, any
live request, or execution of V5, V6 or V7.

V5 admitted a simulated GET at 1,799.75 seconds and let TCP/TLS setup lead to an
HTTP send at 1,800.25. V6 inserted post-connect and per-write monotonic checks
and conservatively marked late or partial writes. V7 retains those protections,
checks the application TCP-to-TLS boundary, stops new response reads
at the cutoff and corrects the order of connection close and ownership release.

The clock check and OS socket invocation are not atomic. The injected
precheck-to-call race is allowed by the architecture and must be recorded as
uncertain, charged and not retried. No guarantee is made about physical
first-byte egress, queued TLS/TCP bytes, server receipt or the exact completion
time of DNS, address fallback inside the already-admitted stdlib connection
operation, a native call, filesystem or SQLite I/O. Physical-egress
enforcement would require a separate lower-layer mechanism and qualification.

The collection window never extends to make room for shutdown. The runner uses
finite socket timeouts clipped to the remaining window for setup, writes and
new raw response reads. Nonblocking write readiness and retry waiting are
cooperative. Once a synchronous call returns the runner closes without waiting
for a TLS shutdown handshake or a drain-to-response, then performs local
fenced finalization. This is a bounded application sequence, not a real-time
OS or storage completion guarantee.
