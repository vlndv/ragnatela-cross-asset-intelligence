# OANDA HTTP 504 Root-Cause Investigation

## Evidence boundary

`tools/r6_3_oanda_evidence_audit.py` opens the protected R6.2 SQLite database with URI `mode=ro` and `PRAGMA query_only=ON`. It reconstructs only persisted, sanitized rows. Raw response bodies, headers, DNS/TLS traces and secrets were neither accessed nor copied.

## Established facts

| Fact | Evidence |
|---|---|
| Two collection runs exhausted | `collection_runs` rows `3ce291d070594846b19d2ef063e0667a` and `700d288ca3c34552a5d118fc65d30d3f`, status `FAILED` |
| Failure type | Both finished with `READONLYTRANSPORTERROR` |
| Failed HTTP attempts | Four per collection, retry counts 0–3, all status 504 |
| Local timeout | 10 seconds in `ReadOnlyHttpsTransport` |
| Observed 504 durations | 5.187–5.758 seconds |
| Connection policy | A new `HTTPSConnection` was created and closed per request |
| Recovery | Gaps closed 30.786 and 31.795 seconds after the failed runs finished |
| Circuit | One failed collection increments the breaker once; intervening success resets it; threshold five was never reached |

HTTP 504 is an application-layer gateway response. Because every response arrived before the local timeout, these eight events were not client socket timeouts. The identical 192,117-byte bodies and similar latency suggest a repeatable gateway response, but bodies were not retained and content cannot be asserted.

Failures were not instrument-exclusive. Incident one failed XAG on attempts 0–2 and XAU on attempt 3. Incident two failed XAG on attempt 0 and XAU on attempts 1–3. XAU also returned HTTP 200 within both failed collection sequences. This rules out a simple claim that only XAG was unavailable.

## What cannot be established

- Which OANDA or intermediary gateway produced the 504.
- Whether an OANDA backend, regional network path, proxy, or connection-setup behaviour was causal.
- Provider correlation across requests: OANDA `RequestID` response headers were not stored.
- Response server, cache, `Via`, or retry headers.
- Whether persistent connections would have prevented either incident.

## Root-cause statement

The proximate cause was repeated HTTP 504 responses returned to read-only candle GETs until the four-attempt collection budget was exhausted. The evidence supports an upstream/gateway-class response rather than a local timeout, but it does not support attributing the ultimate fault exclusively to OANDA. RAGNATELA's per-request connection recreation is a documented client weakness and plausible contributing exposure, not a proven cause.

## Remediation

1. Preserve the failed R6.2 records and gates unchanged.
2. Retain safe OANDA RequestID, duration, failure class and connection-policy evidence (implemented here).
3. Fixture-qualify a persistent-connection transport with bounded recreation after protocol errors before any live activation.
4. Keep retry/circuit values unchanged unless a separately versioned protocol is authorized.
5. Compare future incidents by RequestID, gateway headers, instrument, attempt and connection generation.
