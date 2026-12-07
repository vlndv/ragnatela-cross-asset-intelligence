# R6.5.1 Final Engineering Qualification

Final classification: `R6_5_1_LIVE_RUNNER_ENGINEERING_PASS`.

| Mandatory gate | Result | Evidence |
|---|---|---|
| Executable CLI exists | PASS | `r6-5-1-live-ab-run`; installed-wheel import |
| Exact candidate/protocol verification | PASS | runner preflight; mismatch tests |
| Receipt and timestamp gate | PASS | pending, mismatch, future and unknown-field tests |
| Credential after complete preflight only | PASS | call-order and missing-credential tests |
| Read-only routes/exact query | PASS | budget/transport allow-list tests |
| Balanced 30-block schedule | PASS | schedule and 120-GET end-to-end fixture |
| Absolute 480 GET ceiling | PASS | durable 481st-rejection test |
| Retry/circuit semantics | PASS | existing collector and focused fault regressions |
| Persistent lifecycle and HTTP visibility | PASS | R6.4/R6.5 preservation tests |
| SQLite generation fencing | PASS | fenced end-to-end lifecycle and full regressions |
| Shutdown/lease release | PASS | final `STOPPED`, `RELEASED`, no lease mirror |
| Crash recovery | PASS | no-replay same-run recovery fixture |
| Python 3.11 and 3.14 | PASS | 381 passed, one intentional skip each |
| Numerical preservation | PASS | 74/74 each |
| Package/static/security | PASS | build, Twine, installed wheel, Ruff, Bandit review, audit, secret scan |
| R6.2 classification/evidence | PASS | no protected artifact changed; `R6_24H_ENDURANCE_PARTIAL` preserved |
| Live traffic/credential access | PASS | zero / zero |

Known limitations: offline fixtures establish mechanics, not live OANDA reliability; the Windows clock parser requires the expected `w32tm` status fields; process discovery requires CIM access; an interrupted arm is deliberately sacrificed rather than replayed; this 30-minute design cannot establish 24/7 reliability or remediation of rare HTTP 504 events.

Owner action required: issue a new private receipt under `RAGNATELA_R6_5_1_OWNER_AUTHORIZATION_V1`, replace `PENDING_OWNER_DECISION` with `AUTHORIZED`, provide a real offset-aware UTC approval timestamp, retain every other frozen field, validate it while the executable candidate is checked out, and explicitly authorize exactly one bounded run. The prior R6.5 timestamp is not reusable.

Until that decision: `R6_5_1_LIVE_AB_NOT_AUTHORIZED`, `R6_5_1_LIVE_AB_NOT_EXECUTED`, and `PERSISTENT_TRANSPORT_NOT_PRODUCTION_ACTIVATED`.
