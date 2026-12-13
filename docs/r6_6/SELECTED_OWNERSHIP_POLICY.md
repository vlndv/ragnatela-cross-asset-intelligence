# Ownership policy decision

The current executable remains under Model A and retains global V7 process discovery as mandatory. Model C is the preferred design for a separately qualified successor. Model B alone cannot satisfy the ownership, fencing and resource-isolation contract.

A successor should validate the candidate, receipt, clock and declared identities before reserved-state creation. It should pin eligible local volume and directory identities, establish non-overlapping evidence and database reservations, and strictly validate or initialize the authority schema under one SQLite write transaction. Startup, shutdown, recovery, offline writes and restore must respect the same resource reservation. Admission and TLS write checks should observe ownership-loss state without weakening the existing monotonic deadline or uncertain-write accounting.

If an endpoint is required, acquire and retain an exclusive listener before accepting work. A fresh evidence reservation must survive process death as bound run evidence and exclude concurrent recovery. Fenced STOPPED and final operational evidence must precede release. Cleanup may close separately owned resources after release. It must retain a failed or incomplete launch whenever reusing its state cannot be proven safe.

Keep process diagnostics with explicit degraded status. Continue blocking contradictory authoritative state, positive same-resource conflict evidence, ownership or resource acquisition failure, unsafe file identity, unusable time/authorization and invalid recovery. Caller PID and creation identity remain useful for operator investigation. No revised decision policy was implemented.
