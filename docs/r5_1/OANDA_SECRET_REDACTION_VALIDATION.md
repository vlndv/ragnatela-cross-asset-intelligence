# OANDA Secret Redaction Validation

Tests prove that secret material is excluded from dataclass repr, provider-check JSON, error
classification and request evidence. The diagnostic never returns a value, prefix, suffix, length,
hash, target inventory, username or account identifier. Existing recursive log redaction remains
passing.

The live credential was read only from the exact owner-provisioned target into provider memory.
Source, evidence and staged-content scans found only configuration names, blank examples and the
clearly labelled `SYNTHETIC_TEST_VALUE` fixture. No real secret was copied, displayed, logged,
stored in evidence/SQLite or committed.
