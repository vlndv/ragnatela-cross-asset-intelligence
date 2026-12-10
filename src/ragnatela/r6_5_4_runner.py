"""Frozen authorization identity and CLI entry for R6.5.4."""

from functools import partial

from ragnatela.r6_5_1_runner import (
    R654_AUTHORIZATION_SCHEMA,
    R654_PROTOCOL_ID,
    R654Protocol,
    authorization_draft,
    validate_authorization,
)
from ragnatela.r6_5_1_runner import run_from_cli as _run

run_from_cli = partial(_run, protocol_type=R654Protocol)

__all__ = [
    "R654_AUTHORIZATION_SCHEMA",
    "R654_PROTOCOL_ID",
    "R654Protocol",
    "authorization_draft",
    "run_from_cli",
    "validate_authorization",
]
