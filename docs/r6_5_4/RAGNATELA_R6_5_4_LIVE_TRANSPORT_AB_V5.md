# RAGNATELA_R6_5_4_LIVE_TRANSPORT_AB_V5

| Binding | Frozen value |
|---|---|
| Executable commit | e467fb02bda5a07d3d892e07235bc9e43fbfd776 |
| Executable tree | 1a34f4dd248ec256f5bad6075e62b5c652588ede |
| Protocol fingerprint | 96abf12d803c7323e943d21d19e63f34dd64aa8192fa93cda7af0abe0cac9eae |
| Discovery policy | RECONCILED_WINDOWS_DISCOVERY_EXACT_PYTHON_AND_SQLITE_OWNERSHIP_V5 |
| Pending schema | RAGNATELA_R6_5_4_OWNER_AUTHORIZATION_V4 |
| Proposed run | R6-5-4-LIVE-AB-PROPOSED-001 |

V5 changes the Windows discovery and identity contract and its version bindings.
Payload equality with matched candidate placeholders differs from V4 only in
protocol ID and conflict-policy ID. V4 remains frozen and does not authorize V5.

The workload remains 30 balanced crossover blocks, 120 scheduled GETs, and at most
480 transmitted attempts including retries. The immutable 1,800-second deadline
and no-replay/catch-up rules are unchanged. Timeouts remain per socket operation;
the admission deadline is not a new wall-clock guarantee for in-flight I/O.
Both arms use OANDA practice completed XAU_USD and XAG_USD M5 candles, count 48,
price MBA, smooth false, exact read-only candle GET routes and verified TLS.
The four-attempt/three-retry policy with delays 1/2/4 seconds, five-failure circuit
threshold and 300-second reset are unchanged. No trading authority and USD 0.

SQLite fencing, request-budget writes, credential isolation, shutdown and
checkpoint semantics are unchanged. The existing authorization and evidence
paths of earlier versions are not reusable.
