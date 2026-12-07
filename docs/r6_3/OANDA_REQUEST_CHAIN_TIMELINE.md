# OANDA Request-Chain Timeline

All identifiers below are RAGNATELA's sanitized local request hashes, not provider correlation IDs. Endpoint is `/v3/instruments/{instrument}/candles`; frozen query semantics were `granularity=M5`, `price=MBA`, `smooth=false`.

## Incident 1 — collection `3ce291d070594846b19d2ef063e0667a`

Collection: `06:09:56.080526Z`–`06:10:25.275902Z`.

| Attempt | Failed instrument | Request interval UTC | Duration ms | Delay after prior attempt | Local request ID |
|---:|---|---|---:|---:|---|
| 0 | XAG_USD | 06:09:56.264980–06:10:02.022610 | 5757.630 | — | `7537d259…15ab47` |
| 1 | XAG_USD | 06:10:03.237901–06:10:08.475396 | 5237.495 | 1.005180 s | `8cf38d87…6a980` |
| 2 | XAG_USD | 06:10:10.759718–06:10:16.016626 | 5256.908 | 2.004514 s | `b693835c…00e1` |
| 3 | XAU_USD | 06:10:20.021482–06:10:25.270904 | 5249.422 | 4.004856 s | `f439a154…aaab` |

XAU returned HTTP 200 on attempts 0–2. Those observations were not committed as a successful collection because each attempt later failed. Gap `e1628a12…6471` opened with `READONLYTRANSPORTERROR` and closed at `06:10:56.061727Z`, 30.785825 seconds after failure.

## Incident 2 — collection `700d288ca3c34552a5d118fc65d30d3f`

Collection: `07:18:55.809034Z`–`07:19:24.015397Z`.

| Attempt | Failed instrument | Request interval UTC | Duration ms | Delay after prior attempt | Local request ID |
|---:|---|---|---:|---:|---|
| 0 | XAG_USD | 07:18:56.028858–07:19:01.276918 | 5248.060 | — | `ae45127f…32088` |
| 1 | XAU_USD | 07:19:02.280247–07:19:07.467429 | 5187.182 | 1.003329 s | `daaf0d53…f141` |
| 2 | XAU_USD | 07:19:09.469703–07:19:14.793251 | 5323.548 | 2.002274 s | `65c438b9…5ab` |
| 3 | XAU_USD | 07:19:18.797499–07:19:24.010398 | 5212.899 | 4.004248 s | `de1b20f3…1c42` |

XAU returned HTTP 200 immediately before the attempt-0 XAG failure. Gap `5807c861…00b5` closed at `07:19:55.810352Z`, 31.794955 seconds after failure.

## Missing evidence

Provider RequestID, response headers, connection generation and explicit timeout class were not persisted in R6.2. They must remain `NOT_RECORDED`; no values have been reconstructed or invented.
