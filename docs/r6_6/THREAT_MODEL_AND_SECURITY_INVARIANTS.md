# Threat model and invariant review

The reviewed trust boundary covers cooperating RAGNATELA entry points, independent applications, actual Windows launchers, expired or crashing collectors, maintenance tools and ordinary accidental collisions. A user or program with unrestricted write access to every trusted file and the executable can invalidate these assumptions. Immutable Git and receipt checks bind the launch, and SQLite token checks bind mutations in that database. Preserving local resource identity and generation history is a separate requirement.

| Invariant | Independent evidence and disposition |
| --- | --- |
| A · Single authorized writer | Simultaneous fixture found one owner on a stable NTFS SQLite file. Offline handle and bootstrap remain outside the general authority claim. |
| B · Atomic acquisition | `BEGIN IMMEDIATE` before the singleton read and two spawned contenders, including different run IDs. Exactly one committed its run. |
| C · Monotonic generation | Stale takeover produced 1→2. A restored snapshot yielded 1→2→2 across file replacement. Persistent continuity needs a resource epoch or a restore prohibition for identity-bound runs. |
| D · Transactional fencing | Stale operational write failed. Stale reopen committed FTS metadata and an already-open maintenance writer committed a cursor. Universal fencing failed. |
| E · Lease freshness | Fixed logical timestamps, heartbeat rejection after takeover and the explicit real-time heartbeat test exercise different boundaries. Wall clock trust remains a launch dependency. |
| F · Termination on loss | Frozen ownership-loss and shutdown tests passed. The supervisor latch is checked around admitted work. Scheduler pause and nontransactional resources still need a defined ownership-loss contract. |
| G · Successor protection | Stale release returned false, successor mirror and cursor survived. Root-scoped stop markers and maintenance must share the resource guard before making a broader claim. |
| H · Data integrity | The killed synthetic process lost its uncommitted cursor update, preserved the committed cursor and rejected a duplicate run ID. Numerical, Market Memory and graph baseline tests passed. |
| I · Resource isolation | Separate database owners coexisted. Exact fresh directory creation and exclusive loopback bind rejected the second owner for those resources in the fixture. Recovery, maintenance and all supported aliases remain uncovered. |
| J · Authorization integrity | Exact V7 object, protocol, draft and frozen negative receipt tests. No successor protocol exists. |
| K · Read-only provider access | Existing route, parameter, verified TLS, GET-budget and credential-gate tests. No provider traffic. |
| L · Fail-closed uncertainty | Unreadable SQLite rejects and preflight identifies an unknown row, but direct acquisition accepted the synthetic unknown state. |

| Scenario | Current protection and boundary for a successor |
| --- | --- |
| Concurrent starts, different run IDs, same DB | Stable database singleton and write transaction. Lexical alias was tested. |
| PowerShell, package module, installed launcher | Exact self-chain validation. A successor must preserve launch provenance independently of unrelated command lines. |
| Alternate path to DB | `Path.resolve` normalizes common paths. Hard-link identity, junctions, volume aliases and replacement require shared identity rules. |
| Distinct DBs, occupied API endpoint | OS bind. V7 A/B binds none. Qualify an exclusive held bind where the read-only API is enabled. |
| Distinct DBs, shared evidence | Atomic creation protects one fresh path only. Recovery and maintenance require the same held reservation and bound journal. |
| Unrelated Python or BELIAL | Evidence-supported external identity or fail-closed ambiguity. A future policy may treat missing unrelated metadata as diagnostic after scoped authority is proven. |
| Unreadable argv or transient process | V7 blocks unresolved metadata and snapshot disagreement. Preserve discovery errors in diagnostics under any amended policy. |
| PID reuse | Native/provider creation times and ancestry. Authority belongs to token and generation. |
| Paused or expired owner | Stale takeover and transactional fence revoke the old generation. Audit external effects across the same boundary. |
| Abrupt crash | OS closes SQLite handles and rolls back transactional writes. Recovery requires an anchored journal and unexpired original monotonic window. |
| Failed heartbeat | Supervisor latches failure, active writes separately verify the lease. No automatic reacquisition. |
| Unknown authority, lock, corrupt file | Frozen preflight and real SQLite errors. Strict validation must run within the acquisition transaction before replacing a row. |
| Modified or lost mirror | Mirror remains evidence. A mirror alone cannot grant authority. Preserve contradictory recovery evidence. |
| Old journal or finalized run | Original checkpoint, boot, window and journal digest. Stop on unresolved writes or durable STOPPED. |
| Older DB snapshot | Current restore can roll back history. Require cross-entrypoint maintenance reservation and durable epoch, or forbid restoration under an existing run identity. |
| Stale stop command | Root marker currently holds no generation. Owner emergency stop and cleanup need defined target and ownership semantics. |
