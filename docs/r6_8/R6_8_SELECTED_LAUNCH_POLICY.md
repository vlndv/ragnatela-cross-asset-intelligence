# Selected launch policy

Retain Model A and the frozen V5 classifier for the V7 comparison. No process rule, executable source, resource policy or production settings changed. The controlled Windows audit lives under `docs/r6_8/validation` and is review evidence.

The existing order checks bound roots, consent, executable, clock and process evidence before acquiring an evidence guard. It rechecks fresh roots or resume checkpoint under that guard, initializes journal/checkpoint state, acquires SQLite, opens the fenced store, starts the supervisor, checks the immutable deadline and only then calls the V7 credential loader. A failed guard stops startup. An interrupted reservation may leave inert evidence, and a durable stopped or uncertain run cannot be replayed. Transport closure and protected final state precede the ownership release. The outer reservation protects the independent final manifest.

A narrower future controller would have to prove live launcher identity and imported-code provenance, bind a fresh exact decision to the run, establish same-scope admission before credential access, and retain sanitized evidence for rejection as well as success. Keep the current clock, process and resource gates until that work has its own qualification.
