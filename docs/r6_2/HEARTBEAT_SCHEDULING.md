# Heartbeat Scheduling

One bounded in-process ownership supervisor renews the authoritative lease every configured `heartbeat_seconds` using monotonic scheduling and records UTC provenance. The frozen configuration uses 15 seconds, comfortably below the 120-second stale threshold.

The supervisor is independent of provider polling and database processing, so slow calls, backoff and long cycles do not suppress renewal. It has one owner, one thread and a bounded stop/join path. Any renewal failure is latched permanently: the collector stops admitting work, all later fenced writes fail, shutdown is requested, and the process must not silently reacquire.

Wall-clock changes do not alter local cadence. Durable UTC timestamps remain necessary for cross-process expiry and audit; a backward timestamp is rejected and a forward jump fails closed through expiry rather than granting extra ownership.
