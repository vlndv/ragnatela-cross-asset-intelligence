# R6.6 findings reproduced

The isolated R6.7 branch starts at the unchanged R6.6 review commit `ee2630ba395161d3db9cd9019e5c62c074a26719`. Its parent is the published V7 documentation commit `12f3864067f3cda45dc387fd0a554d22b0d48e90`. We verified all 26 outgoing R6.6 paths and their committed manifest digests. Detect-secrets reported 52 hexadecimal evidence values in its manifest. An exact remote-ref check showed no existing R6.6 branch. A single normal push created the research branch and a subsequent remote check returned the exact local SHA. [Published R6.6 review](https://github.com/vlndv/ragnatela-cross-asset-intelligence/tree/research/r6-6-authoritative-ownership)

| Finding | Existing behavior reproduced in isolated fixtures |
| --- | --- |
| A · stale bootstrap | Reopening with an expired generation caused a committed SQLite metadata change. A fenced operational write from the stale owner failed. |
| B · offline writer | An offline handle opened before takeover committed while the collector row was active. |
| C · unknown authority | Read-only discovery classified the record ambiguous. Direct acquisition established generation 2. |
| D · restore | In-place restoration repeated generation 2 after an older snapshot. The historical fixture observed distinct tokens. |
| E · shared resources | Both separate databases acquired generation 1. SQLite did not arbitrate the evidence directory or listener. The second bind received Windows error 10048 under a separately held socket. |
| F · clock error | The exact frozen V7 clock functions accepted synthetic synchronization error 2 and a 0.0308857-second offset. The fixture never invoked a Windows service change. |

The R6.6 harness ran afresh against the verified branch baseline before editing. Raw synthetic logs remain in the ignored qualification directory. No historical private database, provider credential or operational process was used.
