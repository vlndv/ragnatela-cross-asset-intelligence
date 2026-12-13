# Ownership architecture options

| Model | What it enforces | Decision |
| --- | --- | --- |
| A · Frozen V7 | Mandatory global discovery, exact self/ancestry checks, early same-root rejection, a read-only SQLite assessment and later atomic lease acquisition | Retained. It blocks on ambiguous external processes and supplies no atomic reservation for their future actions. |
| B · SQLite-only launch authority | Serializes ownership and normal fenced writes to one stable SQLite database | Rejected as a replacement. Acquisition alone accepts unknown ownership states. Bootstrap, maintenance, database replacement and cross-database resources are outside its guarantee. |
| C · SQLite with scoped resource guards | Would combine the same database fence with physical resource identity, an exclusive evidence reservation and a held listener only when required | Selected for a future qualification. Directory creation and Windows exclusive bind were demonstrated in fixtures. The end-to-end contract across startup, crash, recovery and maintenance is unproven. |

Model C has a narrower runtime dependency on Windows process metadata and a broader explicit resource contract. The evidence does not show that its integrated implementation is simpler or safer than V7. The replacement decision requires an implementation with cross-entrypoint coverage and measured failure behavior.
