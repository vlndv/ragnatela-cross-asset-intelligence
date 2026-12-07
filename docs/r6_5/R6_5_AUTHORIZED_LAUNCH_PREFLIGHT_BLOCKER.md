# R6.5 Authorized Launch Preflight Blocker

Review timestamp: `2026-12-07T15:40:19Z`

Owner decision received: `AUTHORIZED` at `2026-12-07T15:38:26.2247491Z`

Run: `R6-5-LIVE-AB-PROPOSED-001`

Classification: **`R6_5_LIVE_PREFLIGHT_BLOCKED`**

Execution status: **`R6_5_LIVE_AB_NOT_EXECUTED`**

## Outcome

The launch stopped before receipt activation, credential access, state/evidence-root creation or the first GET. The frozen executable candidate does not contain a candidate-bound live R6.5 runner. Creating or improvising a launcher now would introduce executable behavior outside candidate `e24abbbc3474a29f199da34a106e072afb9a6c15` and tree `d39e48529bde10d46181f72c8cb2646598196b5a`, violating the authorization identity and fail-closed requirement.

## Preflight matrix

| Gate | Result | Evidence |
|---|---|---|
| Owner timestamp | PASS | Offset-aware `2026-12-07T15:38:26.2247491Z`; observed in the past at validation |
| Candidate commit | PASS | exact `e24abbbc3474a29f199da34a106e072afb9a6c15` |
| Candidate tree | PASS | exact `d39e48529bde10d46181f72c8cb2646598196b5a` |
| Candidate source isolation | PASS | no `src`, `tools`, `tests` or `pyproject.toml` difference between candidate and current documentation HEAD |
| Protocol fingerprint | PASS | recomputed `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f` |
| Frozen draft | PASS | public and private pending copies both SHA-256 `37f3a71d63ad41ff492e6213d1c041b83ee4eb169a728e0388c57fa873d35cb0` |
| Windows Time | PASS | running; Leap Indicator 0; stratum 5; source `time.windows.com,0x8`; last sync `2026-12-07T15:37:05Z` |
| Clock offset | PASS | samples -0.2271973, -0.2233228 and -0.2235133 seconds; maximum absolute offset below 2 seconds |
| State root | PASS | absent; identity `24ccb31c649dc331010b6695a1bf733134c3d270806e0272eac6503a4459f5cb` |
| Private evidence root | PASS | absent; identity `fffae44391734e070ef5dfdc8657f5f2af7756390cc03037d2936fc778c4ee45` |
| Process conflict | PASS | zero matching active RAGNATELA collectors |
| SQLite ownership/lease conflict | PASS | state root absent; no database or lease exists |
| Protocol/schedule/budget controls | PASS | focused R6.5 file: 34 passed; exact schedule/fingerprint tool passes |
| Candidate-bound live runner | **FAIL** | no executable R6.5 live command or runner exists in the frozen candidate |
| Credential source validation | NOT REACHED | prohibited after a preceding failed gate |
| Live endpoint/TLS validation | NOT REACHED | zero network requests admitted |

## Direct blocker evidence

The only candidate R6.5 command tool is `tools/r6_5_protocol.py`. Its source declares `Offline-only R6.5 protocol inspection and receipt validation` and exposes only `fingerprint`, `schedule` and `validate-receipt`.

The candidate test `test_protocol_tool_contains_no_live_execution_or_credential_lookup` expressly requires that tool to contain none of:

- `HTTPSConnection(`;
- `load_oanda_credential(`;
- `CredReadW`;
- `OandaPracticeCandlesProvider(`;
- `run_forever(`.

The installed `ragnatela` CLI contains no R6.5 command. `src/ragnatela/r6_5_live_ab.py` provides immutable protocol, budget, authorization, checkpoint-analysis and offline schedule primitives, but no receipt-gated live orchestration, timed block runner, credential-bound launch command or complete private-evidence lifecycle.

## Fail-closed preservation

- The private receipt remains `PENDING_OWNER_DECISION` with `approved_timestamp=null`; it was not converted to executable authorization.
- Credential Manager was not accessed.
- No OANDA request was sent; transmitted GET count is zero.
- State and private-evidence roots remain absent and fresh.
- No SQLite database, lease, deadline, checkpoint or live evidence was created.
- R6.1-R6.4 evidence and the R6.2 `R6_24H_ENDURANCE_PARTIAL` classification remain unchanged.
- No expenditure, trading authority, production activation, failover, service/task installation or main merge occurred.

## Required remediation authority

Live execution requires a separately reviewed candidate that contains a deterministic receipt-gated runner implementing the frozen schedule, deadline, budget, ownership, credential, evidence, stop, shutdown and finalization controls. Because that changes executable content and its tree identity, it requires a new candidate SHA/tree and a new protocol/owner receipt binding that exact runner. The current authorization cannot be applied to an unversioned wrapper or a different candidate.
