# R5.1 Duplicate Prevention

`DUPLICATE_PREVENTION_PASS`.

Candidate-03 recorded zero attempted duplicate inserts and zero duplicate persisted identities.
The process restart legitimately advanced the OANDA cursor and appended new completed intervals;
it did not replay an existing identity. H.10/H.15 returned no new daily rows and were not treated as
failed sources. Existing unique constraints and restart regression tests remained passing.
