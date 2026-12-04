# R5.1 Four-Hour Protocol

Status: `FROZEN_BLOCKED_BEFORE_START`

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
