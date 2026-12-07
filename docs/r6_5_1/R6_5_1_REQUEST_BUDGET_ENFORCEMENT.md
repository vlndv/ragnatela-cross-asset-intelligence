# Request-Budget Enforcement

The frozen ceiling is 480 transmitted GET attempts. `DurableRequestBudget.authorize` validates policy, exact path and attempt 0–3, checks the immutable-deadline admission guard, and fsyncs the admission event before delegating to the transport. The 481st event raises before transmission.

The deterministic ceiling test wrote exactly 480 events and proved event 481 neither changed memory nor the ledger. Deadline rejection consumes no budget. Same-run recovery validates sequence continuity and restores the prior count; a ledger over 480 is rejected.

Connection recreation remains distinct from an application attempt and cannot authorize another GET.

