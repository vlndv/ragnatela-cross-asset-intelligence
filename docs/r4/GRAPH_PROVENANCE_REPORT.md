# Graph Provenance Report

Every R4 analytical edge references the persisted relationship record that produced it. Its `input_fingerprint` hashes the ordered observation IDs and calculation version; the observation IDs are also disclosed for inspection. Valid time is the relationship as-of time, while record and first-available time are the calculation availability time.

The edge classification is descriptive. Correlation records do not use `CAUSES` or `PREDICTS`, and no value is represented as a probability.
