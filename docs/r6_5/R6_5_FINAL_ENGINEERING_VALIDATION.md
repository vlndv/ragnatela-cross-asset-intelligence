# R6.5 Final Engineering Validation

Candidate: `e24abbbc3474a29f199da34a106e072afb9a6c15`

Tree: `d39e48529bde10d46181f72c8cb2646598196b5a`

Protocol fingerprint: `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`

## Preparation gate matrix

| Gate | Result |
|---|---|
| Exact R6.4 publication baseline | PASS |
| R6.4 candidate/tree unchanged | PASS |
| Persistent policy disabled by default | PASS |
| Balanced deterministic schedule | PASS |
| Exact equal candle requests | PASS |
| Fail-before-send 480-GET ceiling | PASS |
| Retry/circuit semantics | PASS |
| 504/stale-socket visibility | PASS |
| Connection generation/age/idle metrics | PASS |
| TLS/GET-only security | PASS |
| Fresh roots and authorization validator | PASS |
| SQLite ownership/fencing | PASS |
| Data/cursor/memory/graph preservation | PASS |
| Python 3.11/3.14 | PASS — 362+1 each |
| Numerical certification | PASS — 74/74 each |
| Package/security validation | PASS |
| Protected evidence | PASS — unchanged |
| Live OANDA/credential access | PASS — zero/none |
| Production activation | PASS — none |

## Final questions

1. **Was the R6.2 final endurance outcome verified?** No. At 13:10:46Z the collector was active and its 14:17:59Z deadline had not passed; final status was not yet authentic.
2. **What was its actual final classification?** Not yet verifiable. The known mandatory provider-failure gate makes PARTIAL expected, but R6.5 does not present expectation as a final classification.
3. **Were original acceptance gates preserved?** Yes. No R6.2 criterion, threshold, warning or failure record changed.
4. **Is R6.4 candidate identity unchanged?** Yes: commit `00f62c9ce39752210e3697eebc78527ffc8300b8`, tree `dc9f9949d549721ad007a449e989b54f470354b5`.
5. **Is persistent mode disabled by default?** Yes; default remains `PER_REQUEST`.
6. **Is the A/B design balanced and deterministic?** Yes: 30 alternating-order sequential blocks, 15 first positions per arm.
7. **What schedule was selected?** Odd blocks A→B, even blocks B→A, nominal offsets 0–1,740 seconds at 60-second intervals, no overlap/catch-up.
8. **Proposed maximum duration?** 1,800 seconds (30 minutes).
9. **Maximum request count including retries?** 480 transmitted GETs; 120 scheduled without retries.
10. **Does it avoid concurrent ownership conflicts?** Yes. One sequential coordinator and fresh isolated state; no shared R6.2 database/lease.
11. **Does it avoid contaminating R6.2 evidence?** Yes. No R6.2 artifact was opened writable, reused or modified.
12. **Are the same candle parameters used?** Yes: XAU_USD/XAG_USD, M5, count 48, MBA, smooth false, completed only.
13. **Are HTTP 504 failures counted?** Yes, as genuine failed HTTP attempts in the denominator.
14. **Are exhausted runs still failures?** Yes; recovery never rewrites them.
15. **Are stale-socket attempts included?** Yes, in attempts, failures, retry consumption and recovery latency.
16. **Is TLS verification unchanged?** Yes; default context, certificate and hostname validation remain enabled.
17. **Is GET-only unchanged?** Yes; only the two allow-listed instrument candle paths are eligible.
18. **Are Market Memory and graph invariants preserved?** Yes; no relevant code/schema changed and full/numerical suites pass.
19. **Are all 74 fingerprints unchanged?** Yes, 74/74 on both interpreters.
20. **Did both full regressions pass?** Yes, 362 passed and one established intentional skip on each authoritative serial run.
21. **Were live OANDA requests made?** No.
22. **Were real credentials accessed?** No.
23. **Was expenditure incurred?** No; USD 0.
24. **Was production activation performed?** No.
25. **What is the new candidate SHA?** `e24abbbc3474a29f199da34a106e072afb9a6c15`.
26. **What is the protocol fingerprint?** `55ca14d83aa6c985467ddda96ee9703fa78b028c05c2c35acffeaa3a5f22f35f`.
27. **What owner approval is required?** A separate `AUTHORIZED` V1 receipt with aware timestamp binding the exact run, candidate/tree/fingerprint, root identities, credential source, instruments/M5, both policies, 1,800 seconds, 480 GETs, three retries, stop/recovery policy, USD 0 and trading authority NONE.
28. **What evidence is sufficient for production recommendation?** At minimum: an authorized live mechanical run with complete evidence, material connection reduction, identical data semantics, no retry/circuit/cursor/fencing/shutdown regression and acceptable resources across multiple market sessions. A reliability-based recommendation additionally needs enough independent provider incidents under a predeclared extended protocol; a failure-free 30-minute run is insufficient.

## Classification

`R6_5_LIVE_AB_PREPARATION_PASS`

`R6_5_LIVE_AB_NOT_AUTHORIZED`

`R6_5_LIVE_AB_NOT_EXECUTED`

No `PERSISTENT_HTTPS_LIVE_RELIABILITY_PASS`, `OANDA_HTTP504_REMEDIATED` or `R6_5_LIVE_AB_PASS` classification is made.
