# R5 24-Hour Soak Acceptance Matrix

These thresholds are frozen for a future test: elapsed at least 86,400 monotonic seconds; three of
three adapters configured; USD 0; SQLite integrity always `ok`; zero unclassified gaps, cursor
regressions, persisted duplicates, backdated records, credential leaks, broker mutations, or
unexplained locks; 100% scheduled API reads successful; backup and isolated restore successful;
queue below 10,000; bounded retries and at most the owner-approved restart count.

OANDA completeness is judged only for completed M5 candles and must classify market closures.
H.10/H.15 are delayed official daily sources; repeated six-hour checks are expected to return no new
row between releases. Resource median/P95/max and trend must be reported without retroactive limits.
Any changed threshold requires a new test identity before execution.
