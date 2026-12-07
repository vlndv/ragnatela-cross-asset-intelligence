# R6.2 Authentic Final Qualification Review

Review identity: `RAGNATELA_R6_2_FINAL_AND_R6_5_AUTHORIZATION_GATE_V1`

Run: `R6-2-24H-20261206-A`

Frozen candidate: `a7e6d76946d179de5964023fa183cf587fc66406`

Frozen protocol: `RAGNATELA_R6_24H_PROTOCOL_V2`

Protocol SHA-256: `ee5ec3f49379d93d68ca365e2cd8f7707832d7a8958f51ee18f88b7f089d30fc`

## Final classification

The stable execution ledger classifies the run as **`R6_24H_ENDURANCE_PARTIAL`**. This is the authentic harness result, not an inferred classification. The mandatory `no_unexpected_provider_failures` gate is `false`; the result therefore cannot be PASS even though every other frozen harness gate passed.

Primary evidence is the immutable post-exit ledger at `%LOCALAPPDATA%\RAGNATELA\R6_2\future-24h\private-evidence\R6_24H_EXECUTION_LEDGER.json`, SHA-256 `05a4d92138b53513360d0dff6b303e7f8b4800f0d31417029ea1257655c0660f`. Two reads five seconds apart after process exit produced the same hash, length 3,811 bytes and last-write time `2026-12-07T14:17:54.7406065Z`.

## Terminal chronology and actual duration

| Event | Authentic result | Evidence |
|---|---|---|
| Start | `2026-12-06T14:17:59.222217Z` | ledger/checkpoint |
| Immutable deadline | `2026-12-07T14:17:59.222217Z` | ledger/checkpoint |
| STOP_REQUESTED | `2026-12-07T14:17:54.397617Z` | ledger timeline |
| FINAL_CHECKPOINT | `2026-12-07T14:17:54.637633Z` | ledger timeline |
| STOPPED | `2026-12-07T14:17:54.667602Z` | ledger timeline and SQLite service heartbeat |
| Ownership RELEASED | `2026-12-07T14:17:54.761053Z`, generation 1 | SQLite `collector_ownership` and history |
| Process absent | first observed `2026-12-07T14:18:09.9199105Z` | read-only PID monitor |

The ledger records `actual_elapsed_seconds=86400`; the final checkpoint records monotonic collector uptime `86400.36` seconds, and the final service metrics record process lifetime `86400.532` seconds. The UTC timestamps from recorded start to STOPPED span `86395.445385` seconds, 4.554615 seconds less than the monotonic duration. Windows Time remained synchronized and supplied valid NTP data, but the available evidence does not establish the exact source of this wall-clock/monotonic difference. The frozen harness evaluates actual duration using monotonic elapsed time and set `full_duration_completed=true`; it did not extend the immutable deadline.

## Frozen gate matrix

| Gate | Frozen criterion | Actual result | Status | Direct evidence | Interpretation |
|---|---|---:|---|---|---|
| `full_duration_completed` | 86,400 actual elapsed seconds; no extension | 86,400 ledger seconds; 86,400.36 checkpoint uptime | PASS | ledger `summary`, final checkpoint, `2026-12-07T14:17:54.667602Z` | Full monotonic duration completed before the immutable UTC deadline |
| `no_administrative_stop` | No owner/emergency stop | `true`; no emergency-stop timeline event | PASS | ledger `summary.gates`, final timeline | Natural bounded completion |
| `provider_registry_complete` | Exact three providers | OANDA practice, Federal Reserve H.10 and H.15; none missing | PASS | ledger configured/missing providers | Frozen registry preserved |
| `source_request_coverage` | Requests from every configured provider and five source series | `true`; XAUUSD, XAGUSD, broad USD, US02Y and US10Y all present | PASS | ledger gate and `R6_SOURCE_COVERAGE.csv` | Complete source coverage; derived series remain separate |
| `sqlite_integrity` | SQLite integrity `ok` | `ok` after release | PASS | ledger and direct read-only `PRAGMA integrity_check` | No repair was run |
| `backup_restore` | Every scheduled/final pair preserves integrity, counts, cursors and snapshot fingerprint | 4/4 pairs pass | PASS | ledger `backup_restore`; four backup/restore files | Historical reproduction and cursor preservation established |
| `api_authenticated_read_only` | protected GET=200, unauthenticated GET=401, POST=405 | 2,592/2,592 GET 200; 288/288 unauthenticated 401; 288/288 POST 405 | PASS | `R6_API_TIMELINE.csv` | 3,168/3,168 expected results |
| `terminal_independence` | Eight screens; lease unchanged | 288/288 probes had eight screens and unchanged lease | PASS | `R6_TERMINAL_TIMELINE.csv` | Read-only terminal did not affect ownership |
| `api_latency_within_frozen_limits` | P95 <=250 ms; maximum <=1,000 ms | median 18.7687; P95 89.3024; P99 138.9636; max 190.7553 ms | PASS | ledger `api_latency_ms` | Frozen thresholds met |
| `zero_expenditure` | USD 0 | `0` | PASS | ledger and owner receipt | No paid service |
| `no_unexpected_provider_failures` | No failed collection runs | 2 failed OANDA collections | **FAIL** | ledger gate; SQLite `collection_runs` | Mandatory provider-reliability gate irreversibly failed |

## Provider failures, retries, gaps and warnings

The final database contains **56 genuine HTTP 504 attempt failures**: 30 XAG_USD and 26 XAU_USD. Retry-number distribution is 35 at attempt 0, 13 at attempt 1, 6 at attempt 2 and 2 at attempt 3. No request used an attempt outside 0-3.

- Forty-eight 504s occurred in 33 collection cycles that subsequently succeeded within the frozen retry budget. These are temporary HTTP failures with successful application-level recovery; they remain failed HTTP attempts.
- Eight 504s occurred in two four-attempt sequences that exhausted attempts 0-3. Those collections remain `FAILED` with `READONLYTRANSPORTERROR`.
- Failure run `3ce291d070594846b19d2ef063e0667a` ended `2026-12-07T06:10:25.275902Z`; its gap closed `2026-12-07T06:10:56.061727Z`.
- Failure run `700d288ca3c34552a5d118fc65d30d3f` ended `2026-12-07T07:19:24.015397Z`; its gap closed `2026-12-07T07:19:55.810352Z`.
- The circuit did not open: the unit is an exhausted collection cycle, the threshold is five, and successful cycles reset it.
- The previously reported count of 42 was an intermediate, non-final count. The immutable final database contains 56. The earlier R6.3 reconstruction correctly identified the eight 504s inside the two exhausted sequences; it did not represent all transient 504s over the completed run.

The retry/circuit machinery behaved as frozen, so all retries and both exhaustions were **policy-compliant operational behavior**. Policy compliance does not make the two exhausted collections successful. Those two failures violate the frozen `no_unexpected_provider_failures` criterion and are the direct cause of PARTIAL.

| Failure/recovery class | Final count | Frozen policy determination | Acceptance-gate effect |
|---|---:|---|---|
| HTTP 504 attempt followed by eventual cycle success | 48 attempts in 33 cycles | Permitted attempt/retry numbers; failure stays visible | Does not itself create a failed `collection_runs` row; remains in HTTP/warning metrics |
| HTTP 504 attempt in an exhausted sequence | 8 attempts in 2 cycles | Attempts 0-3 and 1/2/4-second backoff are permitted; attempt 3 correctly exhausts | Produces two failed collection runs and fails `no_unexpected_provider_failures` |
| `READONLYTRANSPORTERROR` collection outcome | 2 | Required classification after retry exhaustion | Direct evidence for the failed gate |
| Closed recovery gap | 2 provider-failure gaps | Permitted later recovery; original failure history retained | Does not turn the failed collections into successes |
| `REPEATED_PROVIDER_FAILURE` warning | 1 durable warning record | Correct warning for clustered failed HTTP attempts; finally resolved | Resolution does not reset the failed gate |

All three recorded gaps are closed: one `MARKET_CLOSED` gap and two `READONLYTRANSPORTERROR` gaps. Final open-gap count is zero. `EXCESSIVE_DATA_GAPS`, `REPEATED_PROVIDER_FAILURE`, and `PERSISTENT_QUEUE_BACKLOG` are retained in warning history and have final status `RESOLVED`; no open warning remains. Resolution does not erase the provider-failure gate.

## Data, research and resource preservation

- Final database: 697 observations, 0 duplicate record IDs, 0 observation revisions, 3 durable provider cursors, and no cursor loss across any backup/restore pair.
- Market Memory/historical snapshot: final database, final backup and final restore all produce deterministic fingerprint `0a04baf40a41510fbe9eea2ff60bb81b82df6988f1e9ca2c43bed3400d024ef8` at the final known-at/valid-at time.
- Knowledge Graph: 362 nodes, 455 relationships and 455 edges; zero orphan edges, zero edges missing their relationship record and zero revision orphans.
- Four backup/restore pairs passed. Backup SHA-256 values are `184ed894b8ceb22970be6e62921b62166dd47761e595091eba803b766652d0e6`, `0ce36905c5b60a5b7be3a00410ef136f19bcfaa377f747f709ad6befa9ae838a`, `ab3e6bca53240993b2d5094482e457bcb91b67452db23e7de3d6c8c0d141ced4`, and final `fe12342cf475f026f40d6246b078d0069b32efe9a14b35ed5877c507a1c8bb1f`.
- Resource samples: 2,880. Peak working set 84,942,848 bytes; maximum WAL 4,148,872 bytes; database growth 7,434,240 bytes; maximum queue backlog 0; minimum free disk 228,918,886,400 bytes. Every frozen ceiling passed.
- Health samples: 1,904 `HEALTHY`, 972 `DEGRADED`, and 4 `SOURCE_UNAVAILABLE`. Operational continuity and clean shutdown passed; provider reliability did not.

## Readiness implication

R6.2 demonstrates full-duration continuity, clean lifecycle/ownership safety, complete five-source coverage, recovery, reproducible research state, read-only API/terminal behavior and bounded resources. It does **not** qualify unattended production provider reliability because the mandatory provider-failure gate failed. The authentic overall result is PARTIAL and must remain so.
