"""Receipt-bound entry point for the V6 synchronous TLS write guard."""

from functools import partial

from ragnatela.r6_5_1_runner import (
    R655_AUTHORIZATION_SCHEMA,
    R655_PROTOCOL_ID,
    R655Protocol,
    authorization_draft,
    validate_authorization,
)
from ragnatela.r6_5_1_runner import run_from_cli as _run

run_from_cli = partial(_run, protocol_type=R655Protocol)

__all__ = [
    "R655_AUTHORIZATION_SCHEMA",
    "R655_PROTOCOL_ID",
    "R655Protocol",
    "authorization_draft",
    "run_from_cli",
    "validate_authorization",
]
