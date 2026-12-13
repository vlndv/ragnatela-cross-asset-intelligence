# Independent Windows process validation

The standalone review ran eight scenarios in each of four Windows contexts. These are 32 scenario observations, including deliberately demonstrated safety gaps. The unchanged full test suites separately ran 73 V7 closure cases and 42 deadline cases per interpreter. The JSON receipts record only synthetic process IDs, dispositions, generations and integrity results. [Fixture source](validation/ownership_review.py) · [Sanitized receipts](validation/receipts)

| Required scenario | Fixture and observed outcome |
| --- | --- |
| A · Simultaneous ownership | Two spawned processes entered acquisition together. Exactly one obtained generation 1 and committed one run and cursor. The other received active-ownership rejection. Database integrity `ok`. |
| B · Paused owner | Generation 2 took over after a synthetic 121-second advance. Old operation and heartbeat failed, old release returned false, successor cursor and mirror survived. A stale store reopen still committed one bootstrap metadata change. |
| C · Crash | Synthetic child exited with code 73 in an open write transaction. The committed cursor survived, uncommitted cursor rolled back, generation advanced and duplicate run ID was rejected. Integrity `ok`. |
| D · Unrelated Python | A real opaque Python child remained alive during frozen Windows discovery and independent fixture DB acquisition. Restricted discovery had no command line. Ordinary discovery saw the child metadata but snapshot issues prevented a per-child verdict. Frozen deterministic tests independently cover ambiguous and verified external identities. |
| E · Same root, different run ID | Scenario A used two run IDs and a lexical parent-segment path alias. Both targeted the same DB and one was rejected. |
| F · Different roots | Two distinct databases each granted generation 1. Exclusive creation of the same evidence path and an already-held exclusive Windows loopback socket blocked the contender. This qualified primitives only. |
| G · Deadline and uncertainty | Frozen baseline matrix passed on both interpreters, including verified localhost TLS, near-cutoff admission, partial and uncertain writes, crash charges and no replay. |
| H · Shutdown | Frozen event recorder verified V7 closes transport, persists fenced STOPPED and releases ownership. Ownership-loss case preserved the successor and omitted stale final state. |

The explicit 120-second frozen heartbeat test also passed separately under the ordinary Windows token on both interpreters. Sustained ownership was generation 1, the contender was rejected and the owner successfully wrote after approximately 123 seconds. [Regression evidence](R6_6_REGRESSION_RESULTS.md)
