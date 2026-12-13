# Security review

| Scope | Disposition |
| --- | --- |
| Historical publication | Existing R6.8 review was pushed non-force with its original SHA. Its outgoing report-only manifest and 42 local evidence hashes matched. R6.7 and earlier objects remained unchanged. |
| Source audit | Narrow new modules for launcher evidence, consent, denial storage and the prospective pre-credential boundary. Existing V5 launch decisions and R6.7 ownership, storage and transport implementations are preserved. |
| Audit ACL | Real ordinary Temp, Roaming and Local fixture paths each had an additional effective Full Control grant. The checker rejected all three without changing permissions. The actual command correctly returned audit failure. |
| Cryptographic trust | Actual CNG verification passed with a transient synthetic key. No production trust anchor, signature or live AUTHORIZED receipt was created. |
| Static findings | Changed-path Ruff and format passed. Bandit found zero high, nine existing medium B608 warnings and 21 low findings. The three additional low B404 import findings are fixed-argument Git, ACL and CNG subprocess adapters. Source/test secret scanning matched two public data identifiers, 20 hexadecimal fixtures and one synthetic token keyword. |
| Dependency coverage | Fourteen package/version matches per interpreter and no active advisory in the cached PyPI data from 2026-12-07 16:59:16 UTC. Fresh coverage remains unmeasured. |
| Deployment | No real credentials, network transmission to OANDA, broker actions, protected environment modifications, production merge or unattended activation. |

The review scopes evidence to trusted local cooperating processes. It does not claim integrity after arbitrary administrative rewriting or deletion. Malicious commands, command-line secrets and private receipt material do not enter the serialized audit vocabulary. Only the sanitized documentation and test code are candidates for recording.
