# R6 24-Hour Authorization Gate

Status: `READY_FOR_24H_OWNER_AUTHORIZATION`; receipt absent; launch blocked.

The private receipt must be JSON with these exact values plus an offset-aware `approved_at`:

```json
{
  "schema": "RAGNATELA_R6_OWNER_AUTHORIZATION_V1",
  "decision": "AUTHORIZED",
  "protocol_version": "RAGNATELA_R6_24H_PROTOCOL_V1",
  "approved_run_id": "OWNER_ASSIGNED_UNIQUE_ID",
  "candidate_commit": "4e0208c920c448732143b681d1dd9e8100d9d282",
  "source_configuration": [
    "OANDA_XAUUSD_COMPLETED_M5",
    "OANDA_XAGUSD_COMPLETED_M5",
    "FEDERAL_RESERVE_H10_BROAD_NOMINAL_USD_D1",
    "FEDERAL_RESERVE_H15_US02Y_D1",
    "FEDERAL_RESERVE_H15_US10Y_D1"
  ],
  "provider_ids": [
    "OANDA_PRACTICE_CANDLES",
    "FEDERAL_RESERVE_BOARD_H10",
    "FEDERAL_RESERVE_BOARD_H15"
  ],
  "state_root_identity": "SHA256_OF_RESOLVED_STATE_ROOT",
  "maximum_duration_seconds": 86400,
  "credential_source": "WINDOWS_CREDENTIAL_MANAGER",
  "supervision_and_stop": "CHECKPOINTED_LOOPBACK_SUPERVISION_AND_STOP_FILE",
  "permitted_recovery_behavior": "BOUNDED_RETRY_CIRCUIT_BREAKER_AND_THREE_TASK_RESTARTS",
  "data_collection_scope": "READ_ONLY_FIVE_SOURCE_RESEARCH",
  "expenditure_ceiling_usd": "0",
  "execution_environment": "WINDOWS",
  "trading_execution_authorization": "NONE",
  "approved_at": "OFFSET_AWARE_TIMESTAMP"
}
```

The receipt belongs in an ACL-controlled private directory, not Git. Validation fails closed on a
missing file, malformed timestamp, missing/mismatched field, provider mismatch, state-root mismatch,
candidate mismatch, or runtime credential source other than Windows Credential Manager.

After approval, the owner-controlled command is:

```powershell
$env:RAGNATELA_OANDA_CREDENTIAL_SOURCE = 'WINDOWS_CREDENTIAL_MANAGER'
$env:RAGNATELA_OANDA_CREDENTIAL_TARGET = 'RAGNATELA/OANDA/PRACTICE'
$env:RAGNATELA_ENABLE_OANDA_PRACTICE = 'true'
$env:RAGNATELA_ENABLE_FEDERAL_RESERVE_H10 = 'true'
$env:RAGNATELA_ENABLE_FEDERAL_RESERVE_H15 = 'true'
ragnatela r6-qualification-run --run-id OWNER_ASSIGNED_UNIQUE_ID --mode 24h --state-root C:\RAGNATELA\state --evidence-root C:\RAGNATELA\private-evidence --authorization-receipt C:\RAGNATELA\private\authorization.json --candidate-commit 4e0208c920c448732143b681d1dd9e8100d9d282 --api-port 8765
```

Do not run this command until the receipt and actual paths have been independently reviewed.
