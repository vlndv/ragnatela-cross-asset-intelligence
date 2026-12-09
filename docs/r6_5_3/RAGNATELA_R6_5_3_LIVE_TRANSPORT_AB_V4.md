# RAGNATELA_R6_5_3_LIVE_TRANSPORT_AB_V4

| Binding | Frozen value |
|---|---|
| Executable commit | 8c54d67d037406b6075cacfde1fdcaf651634c39 |
| Executable tree | 982c8dccd5b6ad1a5fb8def09ebc3e9ab235f459 |
| Protocol fingerprint | aec80559d9de946f4d47fc23334a97991a951b2d3ae11a5dac44e3537abdf843 |
| Process policy | EXACT_WINDOWS_CLI_CHAIN_AND_SQLITE_OWNERSHIP_V4 |
| Receipt schema | RAGNATELA_R6_5_3_OWNER_AUTHORIZATION_V3 |
| Proposed run | R6-5-3-LIVE-AB-PROPOSED-001 |
| Owner decision | PENDING_OWNER_DECISION |

V4 changes process recognition, launch ancestry verification, and version bindings only.
Comparing protocol payloads with identical candidate placeholders shows that only the
protocol and conflict-policy identifiers differ from V3.

- OANDA practice candle GETs only, on XAU_USD and XAG_USD. Request parameters are
  count=48, granularity=M5, price=MBA, and smooth=false. Only completed candles qualify.
- The 30 one-minute blocks alternate PER_REQUEST and PERSISTENT_EXPERIMENTAL
  with 120 scheduled GETs and a cap of 480 admissions, including retries.
- The original 1,800-second UTC/monotonic admission deadline, no-catch-up/no-replay
  rules, three retries after the first attempt with delays of 1/2/4 seconds, five-failure
  circuit threshold, and 300-second reset are unchanged. Socket timeouts remain
  per operation. The deadline guard does not promise completion of in-flight I/O by the deadline.
- TLS verification, Windows Credential Manager isolation, SQLite fencing, durable
  checkpoints, same-run-only recovery, and emergency stop are unchanged. Expenditure is
  USD 0 and trading authority is NONE.

The Windows entry forms qualified offline are the installed console entry point and
the documented Python package module. Both expose the r6-5-3-live-ab-run subcommand.
The separate documentation commit is not the executable candidate. Qualification used
only argparse help and deterministic fixtures.

The proposed roots are the state and private-evidence directories under the new run ID
in local RAGNATELA R6_5_3 AppData. The pending draft binds their exact path identities.
Neither root was created. The V3 receipt and roots are not transferable.

For a future run, the owner must separately approve one bounded comparison against
this exact commit, tree, fingerprint, run ID and root identities and provide a fresh
offset-aware UTC timestamp. Only then may a separate private V4 receipt be prepared
and validated. A fresh host preflight must establish Windows Time, complete process
identity and ownership, unused roots, and the unchanged transport and safety gates
before accessing the credential or allowing OANDA traffic.
