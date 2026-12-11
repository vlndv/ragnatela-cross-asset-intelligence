# RAGNATELA R6.5.5 V7 protocol amendment

This frozen research protocol implements an application-level cutoff, not a
physical first-byte egress guarantee. It does not authorize live activity or
change the immutable V6 protocol or unused V5 receipt.

| Binding | Frozen value |
|---|---|
| Protocol | RAGNATELA_R6_5_5_LIVE_TRANSPORT_AB_V7 |
| Protocol fingerprint | 6737f9224ad1b10a5043ce10263aa1d251922fae3c14ad1a4df43545300e3f4d |
| Executable commit | 25672118885c224f22144c8c7e3dcace4d73d7d3 |
| Executable tree | fa70a3853b487e9fe6c75b1c2ea3c719c9822f23 |
| Proposed run | R6-5-5-V7-LIVE-AB-PROPOSED-001 |
| Authorization schema | RAGNATELA_R6_5_5_OWNER_AUTHORIZATION_V6 |
| State-root identity | 88a73ea661fe2db2a317948580f6be8be5a4f3ac3cddbc484989751e9168a347 |
| Private-evidence-root identity | 2b32c923aa90bade5492fea168b565492695f393d85e6fa337f0ed1b122afc9c |
| Stop conditions | RAGNATELA_R6_5_5_STOP_CONDITIONS_V7 |
| Recovery | SAME_BOOT_SAME_RUN_ANCHORED_JOURNAL_NO_UNCERTAINTY_OR_REPLAY |

The roots are state and private-evidence beneath the proposed run directory
under the ordinary user's %LOCALAPPDATA%/RAGNATELA/R6_5_5_V7. They are not
created during qualification. Any future private receipt must be outside both
bound roots. Recompute bindings for the intended ordinary user and paths
before any future approval.

## Frozen workload

30 sequential 60-second blocks alternate A→B, then B→A. A is PER_REQUEST
and B is PERSISTENT_EXPERIMENTAL. No overlapping arms, catch-up or restarted
window. The limits are 1,800 monotonic seconds, 120 scheduled GETs and at most
480 conservatively charged GETs. One initial attempt and three retries with
1/2/4-second delays remain. Five exhausted cycles open the circuit, with a
300-second reset. A deadline, stop or uncertainty takes precedence over a
scheduled retry.

Only OANDA practice's verified-TLS GET routes
/v3/instruments/XAU_USD/candles and /v3/instruments/XAG_USD/candles are
allowed. Only completed candles with count=48, granularity=M5, price=MBA and
smooth=false are accepted. No new provider, failover or trading authority.
USD 0 expenditure. Credentials, if later authorized, come only from the
designated Windows Credential Manager practice entry after frozen preflight
and the V7 ownership gate. SQLite generation fencing, data/cursor contracts,
Market Memory and Temporal Knowledge Graph remain unchanged.

## Deadline, uncertainty and closure

An immutable monotonic cutoff is established once at start. When that clock
reads at or past cutoff there is no new block or collection admission,
retry, connection establishment or TLS write. Arm write-ahead intent is not
admission. The runner rechecks after durable intent, around reservation, before
and after the application TCP connection and TLS setup, before and after each
nonblocking write and before resuming after readiness. Socket-operation
timeouts are upper limits and are clipped to the remaining window. After
cutoff no new raw response read is initiated. Response or storage processing
already admitted does not change the write outcome.

DNS and address handling within the admitted stdlib TCP operation remain
outside this guarantee. On return, the guard prevents TLS setup or any HTTP
write if the cutoff has elapsed. Each recreation is a new guarded application
operation. The direct-socket import boundary remains unchanged.

A late, partial or indeterminate write is durably classified, conservatively
charged and stops the run without replay. A crash after reservation with no
durable terminal record is charged the same way. A local write acceptance
is neither provider receipt nor physical egress evidence. A valid precheck
can still be followed by preemption before the native send. A postcheck can
classify the outcome as uncertain, but cannot undo it.

On the normal stop path the runner seals admissions, closes or invalidates
both transports, persists final operational evidence and STOPPED while fenced,
then releases only its own SQLite generation. Local cleanup does not extend
the collection window. Ownership loss or abrupt termination does not
manufacture graceful STOPPED evidence. Recovery is same-run, same-boot and
anchored to the original unexpired window. It cannot replay interrupted arms
or resume with uncertain writes, contradictory evidence, or a finalizing or
stopped checkpoint.

The owner decision remains PENDING_OWNER_DECISION and approved_timestamp
is null. A later explicit approval must bind this exact executable and
protocol to the frozen run ID and roots, and must still pass complete
preflight in the intended ordinary Windows session.
