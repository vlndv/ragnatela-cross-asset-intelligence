# OANDA Secret Redaction Validation

Tests prove that secret material is excluded from dataclass repr, provider-check JSON, error
classification and request evidence. The diagnostic never returns a value, prefix, suffix, length,
hash, target inventory, username or account identifier. Existing recursive log redaction remains
passing.

Source and staged-content scans found only configuration names, blank examples and the clearly
labelled `SYNTHETIC_TEST_VALUE` fixture. No real secret was read, copied, displayed or committed.
