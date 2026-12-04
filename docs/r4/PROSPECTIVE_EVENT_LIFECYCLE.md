# Prospective Event Lifecycle

R4 records immutable lifecycle transitions: `REGISTERED`, `PENDING_OUTCOME`, `PARTIALLY_MATURE`, `MATURE`, `NOT_EVALUABLE`, `INVALIDATED_BY_DATA_QUALITY`, and `ADMINISTRATIVELY_CLOSED`. Registration stores the frozen input snapshot and eligibility version before outcome scheduling.

The existing outcome rows remain `PENDING` until their `matures_at` endpoint. Lifecycle history is appended to `event_state_history`; earlier transitions are never overwritten.
