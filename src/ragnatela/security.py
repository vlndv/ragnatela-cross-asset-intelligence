"""Small deterministic redaction helper for structured diagnostic records."""

from __future__ import annotations

from collections.abc import Mapping


REDACTED = "[REDACTED]"
_SENSITIVE_PARTS = ("api_key", "apikey", "token", "secret", "password", "credential", "account_id")


def redact(value: object) -> object:
    """Return a recursively redacted copy suitable for structured logs."""
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            text = str(key)
            lowered = text.lower()
            result[text] = REDACTED if any(part in lowered for part in _SENSITIVE_PARTS) else redact(item)
        return result
    if isinstance(value, tuple):
        return tuple(redact(item) for item in value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value
