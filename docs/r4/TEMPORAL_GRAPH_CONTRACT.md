# Temporal Graph Contract

The SQLite-backed graph remains append-only and consumer-neutral. Controlled node types are `INSTRUMENT`, `PROVIDER`, `OBSERVATION_SERIES`, `RELATIONSHIP_CALCULATION`, `DIVERGENCE_EVENT`, `REGIME_OBSERVATION`, `RESEARCH_HYPOTHESIS`, `RESEARCH_STUDY` and `FORWARD_OUTCOME`. Controlled relationships exclude causal verbs: `CORRELATED_WITH`, `DIVERGED_FROM`, `OUTPERFORMED`, `ASSOCIATED_WITH_REGIME`, `DERIVED_FROM`, `OBSERVED_BY`, `REGISTERED_AS_EVENT`, `TESTED_IN` and `HAS_OUTCOME`.

Analytical edges carry relationship record ID, value, units, window, sample count, calculation version, input fingerprint, source observation IDs, valid time, record/first-available time, quality and `DESCRIPTIVE_RESEARCH_ONLY`. `causal_claim` is always false for these relationships.
