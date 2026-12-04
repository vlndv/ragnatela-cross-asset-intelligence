# R5.1 Four-Hour Protocol

Status: `CANDIDATE_03_COMPLETED_PASS`

Candidate-01 remains permanently classified `FOUR_HOUR_TEST_NOT_COMPLETED`; its zero-duration
evidence is not combined with Candidate-02.

## Candidate-02 activation record

- Run identity: `R5_1-FOUR-HOUR-CANDIDATE-02`.
- Executable source commit/tree: `75c5e24acfcd09a4f606bd3767d1ff56397c942f` /
  `3ffd2400cfbd4bfb1bae9686568df21fac0663f6`.
- Supervisor: fixed-window `qualification-run` around the existing collector, API and dashboard
  readers; it has no provider, calculation or broker route of its own.
- Configuration fingerprint:
  `b31151a3d1d148703b8425adeaee0302779abbfca0e7b739475177885e7e3e94`.
- Isolated state identity: `R5_1_CANDIDATE_STATE_02`.
- Restored baseline database SHA-256:
  `5d2a5847c92a46f8d769ae5b4f4ed2f5f34376583cda4e82ffeb104ab37c297f`.
- Baseline: 55 observations, two relationships, two graph edges, two provider requests, zero gaps,
  SQLite `ok`, snapshot fingerprint
  `d56a4f6a8c6f69399cef5a8f96b3c5fb53f164ad2ab77b11c745b118ab78883f`.
- Credential qualification reverified at `2026-12-04T14:10:57.881324Z`: Credential Manager,
  OANDA practice, authentication PASS, endpoint PASS, XAUUSD PASS and XAGUSD PASS.
- Provider registry: exactly `OANDA_PRACTICE_CANDLES`, `FEDERAL_RESERVE_BOARD_H10` and
  `FEDERAL_RESERVE_BOARD_H15`, representing the frozen five-source set.
- Separate-state live smoke at `2026-12-04T14:07:18.929399Z`: OANDA SUCCESS, 94 completed metal
  observations, zero failures; H.10/H.15 correctly rate-limited against preserved six-hour cursors.
- Host: Windows build 26200; Python 3.14.6; more than 286 GB free on the state volume; loopback API
  port 8765 unused; no lease, stop sentinel or Candidate-02 evidence directory existed.
- Windows Time service was stopped/manual and was not modified. Three independent NTP stripchart
  samples were between -2.0611 and -2.0616 seconds. Candidate-02 requires absolute external clock
  offset below five seconds at start and finish and uses monotonic time for elapsed qualification.
- Pre-start regression: Python 3.11.16 274/274; Python 3.14.9 274/274; certified numerical suite
  74/74; changed-path Ruff PASS.

This activation record and all thresholds were frozen before the Candidate-02 clock began. The
private state, credential, raw provider payloads and private runtime logs remain outside Git.

## Candidate-02 disposition

Candidate-02 started at `2026-12-04T14:11:57.422455Z` and stopped at
`2026-12-04T16:13:56.654386Z`, an observed UTC window of 7,319.231931 seconds. It passed the
minute-60 adapter-fault recovery but terminated at the minute-120 process-recovery acceptance gate.
It is permanently classified `FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL` and is not combined with any
later run.

The collector recovery itself preserved SQLite integrity, archived the stale lease and completed a
successful post-restart OANDA cycle. The supervisor predicate incorrectly required exact equality
of operational counters and cursor `updated_at` values after that cycle. The isolated correction
requires append-only counts to be non-decreasing and provider cursor positions/timestamps to be
non-regressing. A separate forced-crash smoke then passed active-lease rejection, `STALE` health,
stale-lease archival, restart, cursor continuity and SQLite integrity in 3.813484 seconds.

## Candidate-03 activation record

- Run identity: `R5_1-FOUR-HOUR-CANDIDATE-03`.
- Corrected executable source commit/tree: `30f6dc5d0231d3676ccb4a6f0389f31630b67e86` /
  `56dbfbb124b4f733d679995ca5dc5819b3610521`.
- Configuration fingerprint:
  `79985343de3a62012fc4a695b5e0ca65f8161e69474db66110c9f5d0744cabab`.
- Isolated state identity: `R5_1_CANDIDATE_STATE_03`.
- Supported post-Candidate-02 backup and restored state SHA-256:
  `a2b948a7b7e5b8569a73fdbb7df71e89cca7eb87f3518c8c1566efa1cf8fa9e0`.
- Preserved baseline: 222 observations, 54 relationships, 54 graph edges, 244 provider requests,
  two pending prospective outcomes, SQLite `ok`, deterministic snapshot fingerprint
  `cdca41b5a92752d4126c60c144249886e0c4aff4c7492c2a12efdfc4d641b993`.
- Credential qualification reverified at `2026-12-04T16:18:22.213101Z`: Credential Manager,
  OANDA practice, authentication PASS, endpoint PASS, XAUUSD PASS and XAGUSD PASS.
- Provider registry remains exactly the frozen three adapters/five sources.
- No lease, stop sentinel, Candidate-03 evidence directory or loopback port 8765 listener existed.
- Free state-volume capacity exceeded 289 GB. Three external clock samples were between -2.5543 and
  -2.5549 seconds, within the frozen five-second boundary. Windows settings were not changed.
- Pre-start regression: Python 3.11.16 275/275; Python 3.14.9 275/275; certified numerical suite
  74/74; changed-path Ruff PASS; corrected forced-crash smoke PASS.

Candidate-03 retains the original 14,400-second duration, minute-60 adapter fault, minute-120
verified process crash/stale-lease recovery and minute-180 online backup/restore schedule. No
Candidate-02 elapsed time or favorable observation is credited to Candidate-03.

## Candidate-03 disposition

Candidate-03 started at `2026-12-04T16:19:14.964349Z`, stopped at
`2026-12-04T20:19:15.537525Z`, and completed 14,400.573173 monotonic seconds. All frozen gates
passed without threshold modification. Final classification:
`FOUR_HOUR_SUPERVISED_ENDURANCE_PASS`.

## Identity

- Candidate run: `R5_1-FOUR-HOUR-CANDIDATE-01`.
- Parent commit/tree: `c9d6a328c655c2126f7f18c21f0ea6a17395c51a` /
  `ddc65ddee8922500078fa41767d771ec9bc4a851`.
- Branch: `research/r5-1-oanda-credential-endurance`.
- Frozen executable candidate commit/tree:
  `ee9cb10f4d229a7063e98fe73147acdfa7275611` /
  `a9f95fa659cf9e81b67a3e69cff94da49f2619bb`.
- Planned elapsed duration: exactly 14,400 monotonic seconds.
- Configuration fingerprint:
  `c6baa76b01be92f14b2b51691070072eb496232ff726eb7e156a010b298b35e5`.
- State identity: `R5_1_CANDIDATE_STATE_01`, isolated outside Git.
- Expenditure ceiling: USD 0.
- Credential-source classification at freeze: `CONFIGURATION_NOT_PRESENT`.

The final committed software SHA/tree must be recorded before a run begins. Credential values,
prefixes, suffixes, hashes, Windows account details, raw responses and authenticated request headers
are never evidence.

## Provider registry

Required adapters and sources are frozen as:

1. `OANDA_PRACTICE_CANDLES`: completed `XAU_USD` M5 MBA candles, minimum 60-second interval.
2. `OANDA_PRACTICE_CANDLES`: completed `XAG_USD` M5 MBA candles, minimum 60-second interval.
3. `FEDERAL_RESERVE_BOARD_H10`: broad nominal dollar index, 21,600-second check interval.
4. `FEDERAL_RESERVE_BOARD_H15`: US02Y, 21,600-second check interval.
5. `FEDERAL_RESERVE_BOARD_H15`: US10Y, 21,600-second check interval.

Derived scope remains gold/silver ratio and 10Y-minus-2Y spread. Daily official sources need not
publish a new row during the window; successful availability, identity, last observation, freshness
policy and correct local cadence satisfy their source-availability criterion.

## Exact start gate

Start is forbidden until all conditions pass:

- `provider-check --provider oanda --read-only` returns credential present YES, practice
  environment, authentication PASS, both entitlements PASS and endpoint qualification PASS;
- the credential comes from an explicitly selected RAGNATELA process environment or the exact
  `RAGNATELA/OANDA/PRACTICE` Credential Manager target;
- all three adapters are enabled in the intended collector process;
- a consistent protected-state backup and isolated restore both pass integrity;
- the committed source SHA/tree, Python executable, Windows version, disk capacity, UTC clock,
  state/evidence identities and loopback API configuration are recorded;
- no active lease or stop sentinel belongs to another run;
- private evidence is empty for this run identity.

## Execution and stop

Collector poll is 60 seconds, resource/health sampling 30 seconds and atomic checkpointing 300
seconds. The deadline is `start_monotonic + 14,400`. The terminal sequence is
`RUNNING -> STOP_REQUESTED -> FINAL_CHECKPOINT -> STOPPED`. Owner stop uses
`ragnatela observatory-stop` against the exact state root. No autoextension or persistent startup is
permitted.

Administrative stop conditions are: secret exposure; endpoint/method allow-list violation; any
account, order, trade, position or transaction request; expenditure above zero; provider
authentication failure; database integrity failure; ambiguous lease/process identity; disk below
1 GiB; queue at 10,000; non-loopback API; or loss of supervision.

## Recovery schedule

- Minute 60: adapter-level timeout injection only; require bounded retry/circuit behavior, no
  fabricated record and recovery closure of the outage gap.
- Minute 120: checkpoint PID, lease, heartbeat, cursor digests, counts and integrity; force-terminate
  only the verified candidate collector.
- Reject immediate restart; wait the configured 120-second stale period; restart exactly once within
  the same test window without deleting the lease.
- Minute 180: SQLite online backup and isolated restore comparison.
- Throughout: authenticated loopback API reads, all eight terminal projections and bounded
  historical queries operate concurrently.

Synthetic fault evidence must be labelled separately from authentic OANDA/Federal Reserve evidence.
An implementation correction terminates the candidate and requires a new run identity.

## Frozen acceptance criteria

- Full elapsed duration at least 14,400 monotonic seconds.
- Required adapter configuration 3/3 and source coverage 5/5.
- OANDA authentication and both instrument entitlements qualified before start.
- USD 0; GET-only practice candle endpoints; TLS verification enabled.
- SQLite integrity always `ok`; zero unexplained locks, cursor regression, persisted duplicate,
  timestamp-order violation, orphan graph reference, unsupported mixed-frequency relationship,
  credential leak or broker mutation.
- Every missing interval explicitly classified; daily-source no-change is not failure.
- API scheduled-read success 100%; non-GET remains 405; loopback only.
- Queue below 10,000; bounded retry and one scheduled process restart only.
- Backup/restore counts, cursors, graph/relationship history and snapshot fingerprints equal.
- Alerts deduplicated per incident type/scope.

Memory, CPU time/utilization, SQLite/WAL/disk growth, request volume, snapshot latency, API latency,
queue and health are time-series evidence with median, nearest-rank P95 and maximum where supported.
Thresholds cannot be weakened after start.

## Classification

The current zero-duration candidate is `FOUR_HOUR_TEST_NOT_COMPLETED`. PASS is impossible until the
start gate is satisfied and four actual hours elapse. R5's earlier 180 seconds are not combinable
with any R5.1 run.
