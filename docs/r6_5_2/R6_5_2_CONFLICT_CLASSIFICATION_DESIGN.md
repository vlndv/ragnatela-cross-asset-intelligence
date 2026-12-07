# R6.5.2 Conflict-Classification Design

The V3 probe obtains structured CIM fields without embedding collector search terms. It parses
only executable CLI forms, extracts `--state-root` and `--run-id`, compares normalized exact
roots, and independently reads the SQLite ownership row in read-only mode.

| Classification | Meaning | Preflight action |
|---|---|---|
| `SELF_RUNNER` | current PID has exact executable role, run ID, root, creation time and path | allow |
| `LAUNCHER_HELPER` | lineage helper has no executable collector command, or exact parent launch matches the validated current runner | allow |
| `INDEPENDENT_COLLECTOR` | executable collector command binds the target root | block |
| `SAME_ROOT_ACTIVE_OWNER` | authoritative SQLite generation is fresh and active | block |
| `DIFFERENT_ROOT_COLLECTOR` | exact collector binds another root | allow for this root |
| `STALE_PROCESS_RECORD` | process exited or authoritative generation expired; PID reuse is noted | allow absent other blockers |
| `AMBIGUOUS_PROCESS` | discovery/identity/root/ownership data is missing, inaccessible or invalid | block |

Descendant status alone never grants trust. A current PID is not allowed unless its role, run
identity, root, creation time and executable path validate. A PowerShell child containing a
genuine collector command remains blocked. Missing command lines and failed CIM access fail
closed. No broad process-name exclusion exists.
