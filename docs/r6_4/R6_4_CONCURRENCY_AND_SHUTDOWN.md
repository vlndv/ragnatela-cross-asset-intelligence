# R6.4 Concurrency and Shutdown

One `threading.Lock` serializes establishment, request, response consumption, invalidation and close per transport instance. Two simultaneous real HTTPS callers completed successfully over one connection; the server observed a maximum of one active request. Separate transport objects created independent connections and generation counters.

After an injected failure, the lock was released and a later call could reconnect. No deadlock or shared mutable connection state occurred.

Close during an active request waited for the active bounded socket operation, then closed the retained connection and entered `CLOSED`. Repeated close was harmless. Requests after close failed before a GET. Context-manager exit closed resources. `CollectorService.close` releases any provider-owned transport, and normal `run_forever` cleanup invokes it.

No client background worker, pool, proxy, service or scheduler was introduced. The local test server's fixture thread is test-only and is always shut down and joined.
