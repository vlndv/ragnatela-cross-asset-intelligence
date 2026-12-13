# Credential boundary ordering

The prospective function validates fresh signed consent, records a bounded attempt, checks runtime provenance, requires the mandatory V5 process decision and verifies Windows Time. It then reserves the evidence root and acquires SQLite, opens the fenced store and starts ownership supervision. It rechecks authority and the caller's transport guards, samples the clock again, revalidates consent, atomically consumes the run, and writes a successful before-credential audit. It checks the fence, clock sample and consent once more before dispatching the testable credential-boundary callback.

Synthetic tests prove that ambiguity, expiry, a sync-error status, resource conflict and audit-publication failure prevent that callback. A success marker published before a later denial stays consumed. No audit path labels a real credential as accessed. The separate actual console/module diagnostic evaluates source, host and clock without credentials or authority and exits with denial/inconclusive evidence.

This release does not wire the callback to the real V7 transport loop or to a provider credential. The historical V7 runner stays unchanged. A future integration must prove the exact budget reservation, deadline and graceful STOPPED ordering under the same admission contract and the actual owner trust anchor.
