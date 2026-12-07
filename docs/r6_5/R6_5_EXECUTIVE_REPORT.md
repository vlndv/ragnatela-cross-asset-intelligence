# R6.5 Executive Report

Protocol: `RAGNATELA_R6_5_LIVE_TRANSPORT_AB_V1`

Engineering candidate: `e24abbbc3474a29f199da34a106e072afb9a6c15`

Candidate tree: `d39e48529bde10d46181f72c8cb2646598196b5a`

Protocol fingerprint: `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`

## Classification

`R6_5_LIVE_AB_PREPARATION_PASS`

`R6_5_LIVE_AB_NOT_AUTHORIZED`

`R6_5_LIVE_AB_NOT_EXECUTED`

R6.5 prepared—but did not run—a balanced, sequential OANDA practice transport comparison. The frozen design contains 30 one-minute blocks over a maximum 1,800 seconds. Odd blocks execute `PER_REQUEST` then `PERSISTENT_EXPERIMENTAL`; even blocks reverse the order. Each arm uses the identical XAU_USD/XAG_USD completed M5 request. There are 120 scheduled GETs without retries and an absolute ceiling of 480 GETs including every frozen retry.

The request guard fails before a 481st GET. It rejects any different path, parameter set, policy or collector attempt. There is no live-execution CLI, credential lookup or provider-construction command in the R6.5 preparation tool.

## Evidence

- Python 3.11: 362 passed, one established intentional skip.
- Python 3.14: 362 passed, one established intentional skip.
- Numerical certification: 74/74 on each interpreter.
- Focused transport/protocol/retry/fencing coverage: 78 passed, one established skip.
- Wheel, sdist, Twine, installed-wheel import, Ruff, compileall, Bandit and dependency audit passed.
- Zero R6.5 live OANDA requests, zero credential reads and USD 0 expenditure.

The first Python 3.14 run exposed a real pre-existing stop-file startup race. The collector published its lease before removing a stale stop marker, allowing a new stop request to be erased. R6.5 moved stale-marker cleanup before ownership publication and added deterministic regression coverage. The authoritative serial rerun passed.

## R6.2 boundary

At 2026-12-07T13:10:46Z, R6.2 PID 18344 was still active and its immutable deadline, 14:17:59.222217Z, remained in the future. Final duration, exit, lease release and terminal classification therefore were not verified. Known provider failures and the irreversible `no_unexpected_provider_failures` gate failure remain unchanged; an expected PARTIAL outcome is not presented as a final fact.

## Limitation

The preparation proves mechanical safety, budgeting and reproducibility only. Even a future failure-free 30-minute run would classify HTTP 504 improvement as `NOT_ESTABLISHED`, not PASS. OANDA's [best practices](https://developer.oanda.com/rest-live-v20/best-practices/) support persistent HTTP/1.1 connections, but do not establish a reliability effect.
