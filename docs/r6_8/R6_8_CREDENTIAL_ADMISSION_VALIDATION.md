# Credential admission and consent

V7 validates receipt schema, candidate, protocol, run identity, roots, current Windows Time and process discovery before reserving resources or invoking the real credential loader. Evidence collision, restored-root recovery, invalid receipt and ambiguous process fixtures fail before the loader. After valid acquisition it opens the fenced store, starts the heartbeat supervisor, persists the before-credential checkpoint and checks the immutable deadline. Legacy version branches are not evidence of equivalent credential admission.

The R6.8 fixture used placeholder candidate hashes and an in-memory synthetic consent mapping. Pending consent was rejected. A synthetic timestamp 400 days before the test clock was accepted because the frozen validator requires an offset-aware timestamp and rejects future approval, while it imposes no explicit maximum age. No actual owner receipt or timestamp was minted. The same fixture forced a synthetic ambiguous-process result and observed rejection with no created roots or durable denial receipt. Passing preflights have a bound success record. Those are two independent gaps against the stronger R6.8 requirements for fresh consent and reproducible denials.

No provider credentials were accessed. No transport to OANDA was invoked.
