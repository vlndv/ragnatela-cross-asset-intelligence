"""Package-owned canonical JSON serialization.

This is the standalone equivalent of the only general-purpose Pleroma utility
used by RAGNATELA V1.  Its byte contract is intentionally unchanged.
"""

from __future__ import annotations

import json


def canonical_json_bytes(value: object) -> bytes:
    """Encode *value* as deterministic UTF-8 JSON bytes."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
