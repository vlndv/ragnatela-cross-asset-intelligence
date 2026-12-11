# R6.5.5 hard transmission deadline qualification

**Classification** `R6_5_5_HARD_DEADLINE_ENGINEERING_PARTIAL`.

The offline candidate fixes the V5 TCP/TLS setup race. The tested Windows
user-space implementation cannot make its clock check atomic with the native
socket operation or guarantee when the first packet leaves the host. The
candidate is not live-qualified and the new owner decision remains pending.

## Root cause and correction

V5 charged and admitted a GET at elapsed 1,799.75 s. The connection path could
then complete setup at 1,800.25 s, after which the HTTP library sent without
checking the deadline again. In the per-request policy the library could
establish the connection lazily during send. In the persistent policy a new
connection could also be established during transport handling before the
underlying HTTP request write.

V6 explicitly guards both connection paths and centralizes all GET writes in
one guarded HTTPS connection type. It checks after connection setup and directly
before each nonblocking TLS write. Pre-send rejection is not a transmission.
A partial or late-returning write is conservatively charged, marked uncertain,
and never replayed. The report does not equate a local TLS write with provider
receipt. See the [V6 safety contract](RAGNATELA_R6_5_5_LIVE_TRANSPORT_AB_V6.md)
for scheduling, response, cleanup, recovery, and the remaining race.

## Deterministic evidence

The 42 deadline tests are included in each complete suite. The scope is synthetic
processes, temporary SQLite and journal state, simulated sockets, and verified
loopback HTTPS. The server test advances the deterministic clock during a real TLS
handshake. It records zero GETs at the server for the 1,799.75→1,800.25 s case,
and records the two expected GETs for the non-crossing cases. The persistent arm
uses one handshake for those two GETs, while the per-request arm uses two.

| Cases | Evidence |
|---|---|
| Opening, midpoint, 1,799.75 s | Both policies write normally if TCP/TLS and write return before cutoff. |
| Setup, durable admission, final check | Crossing during TLS or journal persistence does not authorize an HTTP send. At exactly 1,800.00 s the final check rejects. |
| Retry, readiness wait, recreation, idle connection, concurrent close | No new or hidden GET after the cutoff is observed. Tests cover both policies. A connection can be closed without a pending GET. |
| Partial and uncertain send | Partial bytes, a readiness retry crossing cutoff, an unexpected exception after entry, and the injected scheduling race all remain charged and non-replayable. |
| Residual scheduling race | The injected send begins in the fixture at 1,800.25 s after a valid precheck. It is reported uncertain and no second request is sent. This is an explicit counterexample to a physical cutoff guarantee. |
| Ceiling | Both policies allow request 480 and reject request 481 before transport. Definite non-sends and charged uncertainty remain distinct. |
| Recovery and clock | Simulated recovery keeps the original cutoff and unresolved charges. UTC adjustments do not move it. Changed boot identity, expired or inconsistent clocks, and damaged or mismatched journal evidence block. |
| Persistence | The synthetic full runner persists the failure and STOPPED state, releases the SQLite owner, retains the original cutoff and publishes an internal evidence manifest in its temporary fixture. |

## Regression, packaging, and security

| Check | Result |
|---|---|
| Python 3.11.16 complete suite | 521 passed, 1 skipped |
| Python 3.14.9 complete suite | 521 passed, 1 skipped |
| Opt-in real-time SQLite lease qualification | Passed separately on both interpreters. After 121.519 s on 3.11 and 121.527 s on 3.14, the contender was rejected, the original owner still wrote successfully, and SQLite integrity was OK. |
| Numerical certification | 74/74 on each interpreter |
| Existing safety subset | 100 passed before the new focused suite was added to the full regression run |
| Compileall | Passed on both interpreters |
| Ruff | All three new files pass lint and formatting. No new lint findings in modified files. Existing formatting and three lint findings in `observatory_contracts.py` were left unchanged. |
| Packaging | Offline wheel and sdist built. Both passed strict Twine. All 63 wheel Python modules and all nine changed source-archive paths match the candidate's Git blobs. Installed import, module help and console help passed on both interpreters. Help checks are not host preflight. |
| Bandit | Zero medium or high findings on candidate paths. |
| Secret scan | The two flagged 32-character identifiers are unchanged public Federal Reserve package IDs. No credential findings. |
| Dependency advisory replay | Zero active advisories in the local PyPI cache for 14 installed external versions, snapshot 2026-12-07 16:59:16 UTC. No fresh advisory-network query was used. |

The offline release archives are `1.4.1.dev0` with V6 carried by its
protocol identity. Wheel SHA-256 is
`c2578c51b2765e13a50bf4f8a91a00a5688acf9cbfc23d2155059427bf86172c`.
Sdist SHA-256 is
`d683b8a5914d0c3ffcde6bd0d7cb8615a29ec4dbecef36878a038a7fc069e4f6`.

The default-suite skip is the pre-existing opt-in real-time SQLite lease
qualification. It exercises a synthetic independent process and never calls
the provider.

## Preservation and owner decision

The local research branch is `research/r6-5-5-hard-transmission-deadline`.
The executable commit and tree are bound in the draft and protocol amendment.
The separate documentation commit does not change the executable.
No earlier tracked reports, fixtures, or experiment evidence were changed.
Production `main` remains at `5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7`.
The V5 private receipt remains unchanged, with canonical SHA-256
`c685b58def7e1463f94e668260451683b9d6a92680aa230509ebe314a623e024`.
The V5 bound state and evidence directories remain absent. The authentic
R6.2 PARTIAL classification was preserved.

No V6 run directories or real AUTHORIZED receipt were created. The
[pending draft](R6_5_5_PENDING_AUTHORIZATION_DRAFT.json) is not executable
authorization. Its file SHA-256 is
`75f3f3bbf83f16422bf8247d98fdc21a48951fa5b8568370ba2622e162c7af7e`.
No live runner, credential access, OANDA request, protected system
modification, production activation, or main merge occurred.

Keep the V6 draft pending if the literal network-transmission cutoff remains
mandatory. A future live decision must explicitly resolve the enforcement
boundary, separately bind the approved candidate and tree, protocol fingerprint,
fresh run and root identities, and one bounded read-only experiment, and provide
a genuinely fresh owner-supplied UTC timestamp. It must still pass complete
frozen preflight in the intended ordinary Windows session. The V5 receipt
cannot be carried forward.
