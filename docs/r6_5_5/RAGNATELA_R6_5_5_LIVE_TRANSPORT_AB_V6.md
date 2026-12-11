# RAGNATELA R6.5.5 V6 protocol amendment

This amendment is an offline engineering candidate. It does not authorize a
provider request and does not replace or amend the frozen V5 protocol or receipt.

| Binding | Value |
|---|---|
| Protocol | `RAGNATELA_R6_5_5_LIVE_TRANSPORT_AB_V6` |
| Transmission policy | `MONOTONIC_SYNC_TLS_WRITE_GUARD_WITH_DURABLE_UNCERTAINTY_V6` |
| Canonical protocol fingerprint | `48783098c2f8500234ef2104614e100b48a4868d93a1ea60d220217cabbe621c` |
| Executable candidate | `f75ec89fabbf81388b48283f1ba2e72a6f18db99` |
| Candidate tree | `ebbe37fb2f50fdea41e0b753985bc9f5d4c42cc6` |
| Authorization schema | `RAGNATELA_R6_5_5_OWNER_AUTHORIZATION_V5` |
| Proposed run | `R6-5-5-LIVE-AB-PROPOSED-001` |
| State root identity | `d02ff0d563e81f9b6b48eb66f3c49e2201a5c91a303a353ae1a8980d6b2dc354` |
| Private evidence root identity | `81b0e3c8155f23ac2b36cdd34ea3de602ecfb981a2ab6f372836711222e8708d` |

The proposed roots are `state` and `private-evidence` under the ordinary owner's
`%LOCALAPPDATA%/RAGNATELA/R6_5_5/R6-5-5-LIVE-AB-PROPOSED-001`. Neither was
created during offline qualification. Any future receipt must be private and
outside both bound roots.

## Frozen scope

V6 retains V5's 30 sequential blocks at nominal 60-second spacing, alternating
A→B and B→A with no overlapping blocks or catch-up. A is `PER_REQUEST`.
B is `PERSISTENT_EXPERIMENTAL`. The run has 120 scheduled GETs and an absolute
480-attempt ceiling, conservatively including any unresolved transmission. The
1,800-second interval does not restart. Each collection has one initial attempt
and at most three retries with 1/2/4-second delays, a circuit-open threshold of
five exhausted collection cycles, and a 300-second reset. The stop condition
takes precedence over any scheduled retry.

The credential source remains Windows Credential Manager's
`RAGNATELA/OANDA/PRACTICE` entry. The only HTTP routes are verified TLS GETs to
OANDA practice XAU_USD and XAG_USD candle endpoints with `count=48`,
`granularity=M5`, `price=MBA`, and `smooth=false`. Only completed candles
are accepted. V5 process discovery and fail-closed ownership checks are retained
with registration of the new collector command. SQLite generation fencing,
cursor and data rules, Market Memory, and Temporal Knowledge Graph are not
changed. Expenditure is USD 0 and trading authority is NONE.

## Deadline and lifecycle boundaries

| Boundary | Contract |
|---|---|
| Schedule | Freeze monotonic start and cutoff once. Schedule from monotonic offsets. Stop before a new arm at or after cutoff and skip missed arms without catch-up. UTC labels are evidence and the synchronized-clock checks are still enforced. |
| Collection | Check before the arm and each attempt. Durably mark an arm in progress before provider work. No previously admitted arm has an exemption. |
| Connection | Check before TCP/TLS setup. Setup begun before cutoff may return after it under existing timeouts. Recheck after setup, close on cutoff, and do not emit HTTP. Applies to a replacement connection too. |
| Preparation | Only a single reserved, bodyless GET on the exact route and query is valid. Journal reservation is durable before transport work. Request construction, TLS setup, and socket mode changes are before the final check. |
| HTTP write | Check the runtime monotonic clock immediately before each synchronous, nonblocking TLS write invocation. A sample at or after cutoff rejects the write. Never call `sendall` or perform transparent HTTP replay. Recheck after write return and again before any continuation. |
| Retry | A normal, determinate failure retains the frozen policy if the cutoff allows it. A readiness wait is bounded by the remaining write window and transport timeout. A partially transmitted, late-returning, or otherwise uncertain write is not replayed. |
| Response | An already started request may finish response processing using the frozen response timeout and byte limits. It grants no new GET. Confirmation is of the local TLS write, never proof of the provider receiving a request. |
| Cleanup and evidence | After stopping new writes, close the connections, preserve ledger and checkpoint evidence, persist STOPPED while still fenced, then release ownership and finish the immutable-run report and manifest. Response handling, storage, and cleanup may finish after cutoff. |
| Recovery | Preserve the original monotonic start and cutoff. Require a matching Windows boot marker and consistent unexpired monotonic evidence. Recheck that the checkpoint and journal still match after acquiring SQLite ownership. Do not replay interrupted arms. Missing or inconsistent evidence denies recovery. |

The request journal distinguishes `WRITTEN`, `NOT_SENT` and
`TRANSMISSION_UNCERTAIN`. A reservation without a terminal record is also
charged on recovery. Definite rejections do not count as confirmed or charged.
Uncertain writes are not reported as confirmed, but each consumes one of the
480 allowed charges. A write reservation cannot send a second HTTP request.

## What is not guaranteed

V6 closes the setup-to-send hole in V5. It does not provide an atomic
clock-and-send primitive. Windows can preempt the application after the last
sample, including just before the native socket operation. Bytes already queued
can also leave the interface later. The deterministic late-write test makes
that distinction observable. V6 classifies that boundary as uncertain, charges
it, stops, and does not replay. It cannot undo the transmission or certify
that a first byte did not leave the host at or after cutoff.

The 1,800-second monotonic cutoff is an application guard. It is not a deadline
for kernel/TCP egress, server receipt, or the end of cleanup. If first-byte
egress is the mandatory boundary, leave this candidate pending until an
independently testable lower-layer enforcement mechanism is reviewed and
qualified. A pre-send check, smaller timeout, or safety margin cannot by itself
establish atomic enforcement.

Implementation references are [Python's nonblocking TLS guidance](https://docs.python.org/3.11/library/ssl.html#notes-on-non-blocking-sockets)
and [Microsoft's high-resolution timing guidance](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps).
