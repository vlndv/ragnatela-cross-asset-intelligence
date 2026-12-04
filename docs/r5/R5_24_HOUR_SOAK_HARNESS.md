# R5 24-Hour Soak Harness

The command `ragnatela endurance-run` provides a fixed monotonic deadline, unique run identity,
sanitized configuration fingerprint, UTC start/stop, provider request ledger, health/resource
sampling, atomic checkpoints, zero-expenditure enforcement, graceful final checkpoint, and final
JSON/CSV evidence. Provider retries and circuit recovery are bounded; it has no perpetual loop and
does not install startup.

The 24-hour duration is accepted only with the exact authorization marker
`R5_OWNER_APPROVED_24H_SOAK`. That marker is a technical guard, not owner approval. The current task
did not authorize use of it, so no 24-hour invocation occurred.

Future owner-controlled template:

    ragnatela endurance-run --run-id OWNER_ASSIGNED --duration-seconds 86400 `
      --poll-seconds 60 --sample-seconds 30 --checkpoint-seconds 300 `
      --authorization R5_OWNER_APPROVED_24H_SOAK `
      --state-root C:\ProgramData\RAGNATELA\state `
      --evidence-root D:\PrivateEvidence\OWNER_ASSIGNED

Before use, the owner must approve the exact window, supervision/recovery operator, credentials,
state/evidence roots, and frozen acceptance matrix. Automatic startup remains separate and disabled.
