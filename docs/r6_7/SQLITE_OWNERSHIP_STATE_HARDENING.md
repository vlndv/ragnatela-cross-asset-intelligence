# SQLite ownership state hardening

Acquisition enters `BEGIN IMMEDIATE` before reading or changing the lease. It validates the expected schema, singleton row, known ACTIVE or RELEASED state, token and owner ID shape, generation against durable history, finite lease policy and ordered UTC timestamps. A valid stale ACTIVE row can advance to a successor generation. A fresh row remains exclusive. A valid RELEASED record advances normally. A malformed or missing authority record, corrupt database, future heartbeat or orphaned lease mirror fails closed. A published backup cannot act as an operational database.

The fence now binds the owner ID, token and generation to the local database file identity. A multi-link database cannot be opened by a writer. The validator never authorizes a mutation solely from a lease JSON mirror, PID or text path. The SQLite transaction prevents overlapping authorization and writes by cooperating collectors.

The legacy stop flag is cleared only after a successful ownership decision inside the acquisition transaction, before the mirror announces the owner. A rejected competing acquisition leaves the previous owner's stop flag in place. Conditional ownership release still refuses former tokens and generations.
