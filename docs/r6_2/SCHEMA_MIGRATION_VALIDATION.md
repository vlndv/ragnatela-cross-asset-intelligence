# Schema Migration Validation

Schema version advanced from 3 to 4. Migration adds `collector_ownership` and append-only `collector_ownership_history`; existing research tables and records are not rewritten. Pre-release versions 0–3 advance deterministically after additive table creation.

Legacy schema tests preserved observations, Market Memory revisions and API snapshots. Reopening schema 4 is idempotent. An interrupted writer transaction rolled back without a collection row and recovered at the next generation. Backup/isolated restore comparisons retained integrity, counts, cursors and deterministic snapshot fingerprints.
