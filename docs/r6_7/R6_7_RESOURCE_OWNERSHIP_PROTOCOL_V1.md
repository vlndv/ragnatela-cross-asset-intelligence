# RAGNATELA R6.7 resource ownership protocol

| Binding | Value |
| --- | --- |
| Protocol | `RAGNATELA_R6_7_RESOURCE_OWNERSHIP_PROTOCOL_V1` |
| Executable commit | `59a287a64215ef1fc5339c0e49aa4368c2b52c1d` |
| Executable tree | `5d8564aa458fa99806a9116c7ee689d3b0cb1cb0` |
| Canonical SHA-256 | `1c7dc408fee31330bf0621b80bfd8eb2f537bfa6aba66ed458826ae693429059` |
| Scope | Isolated engineering. Future live execution requires separate qualification and a fresh owner decision. |

The fingerprint is SHA-256 over the repository's canonical JSON serialization of the manifest's `canonical_protocol_payload` object. The candidate manifest contains the exact workload and timeout values. This engineering version defines fenced bootstrap, strict ownership records, rollback-isolated restore, scoped resource acquisition, and stricter clock evidence. It preserves the V7 mandatory process gate and the original workload, retry, circuit and deadline contracts.

Storage writes hold an authoritative SQLite transaction. Evidence and backups use their documented independent ownership and publication mechanisms. An invalid record, ambiguous external process, contradictory resource evidence or failed clock check stops entry. Recovery cannot use a restore clone to replay an existing operational run. The safe closure sequence preserves STOPPED under the valid generation before release.

A future live schema must bind commit, tree, canonical live fingerprint, run identity, fresh state and evidence roots, actual scoped resources, the permitted credential source and exact provider terms. It must explicitly carry the deadline, charge ceiling, retry and circuit policy, recovery and stop policy, USD 0 and no trading authority. No live schema instance, approval timestamp or receipt was created by this candidate.

[Canonical candidate manifest](R6_7_CANDIDATE_MANIFEST.json) ? [Storage and resource contract](R6_7_COMPREHENSIVE_REPORT.md)
