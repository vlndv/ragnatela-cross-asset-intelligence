# R6.4 Failure Injection Matrix

| Injection | Layer classification | Connection action | Extra GET? | Result |
|---|---|---|---|---|
| DNS-class `OSError` | client transport | discard/not established | no | PASS |
| Connection refusal | client transport | discard/not established | no | PASS |
| TLS certificate failure | client transport | discard/not established | no | PASS |
| TCP reset / broken pipe | client transport | invalidate | no | PASS |
| Remote EOF / malformed status | client transport | invalidate | no | PASS |
| Slow headers / slow body | client timeout | invalidate | no | PASS |
| Partial body / inconsistent length | incomplete framing | invalidate | no | PASS |
| Response over 2 MB ceiling | byte budget | invalidate without reuse | no | PASS |
| HTTP 429 | HTTP status | reuse only if fully framed | no | PASS |
| HTTP 500 | HTTP status | reuse only if fully framed | no | PASS |
| HTTP 502/503/504 | upstream gateway HTTP status | reuse only if fully framed | no | PASS |
| HTTP 200 + `Connection: close` | successful response, server close | invalidate after complete response | no | PASS |
| Silent idle close | next call fails visibly | invalidate; later caller recreates | no | PASS |
| Valid 200 after recreation | success | generation increments once | no | PASS |
| Explicit shutdown | terminal local state | close | no | PASS |

The matrix is deterministic and offline. It does not identify the ultimate R6.2 gateway component.
