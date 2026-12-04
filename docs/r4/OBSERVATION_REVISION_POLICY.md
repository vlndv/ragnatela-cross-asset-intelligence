# Observation Revision Policy

Provider corrections never update or delete the original observation. A corrected `ObservationRecord` is appended, then linked through `observation_revisions` using a deterministic logical identity, monotonic revision number, superseded record ID, correction record time and mandatory reason.

Identity fields—instrument, provider, provider symbol, source timestamp, timeframe and price basis—must match the superseded record. Current projections may select the latest known version, but every response discloses its revision metadata. Earlier information-cutoff queries reconstruct the earlier known state.
