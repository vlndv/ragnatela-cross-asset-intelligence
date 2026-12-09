"""CLI and frozen authorization identity for the R6.5.3 Windows launch amendment."""

from functools import partial

from ragnatela.r6_5_1_runner import (
    R653_AUTHORIZATION_SCHEMA,
    R653_PROTOCOL_ID,
    R653Protocol,
    authorization_draft,
    validate_authorization,
)
from ragnatela.r6_5_1_runner import (
    run_from_cli as _run,
)

run_from_cli = partial(_run, protocol_type=R653Protocol)

__all__ = [
    "R653_AUTHORIZATION_SCHEMA",
    "R653_PROTOCOL_ID",
    "R653Protocol",
    "authorization_draft",
    "run_from_cli",
    "validate_authorization",
]
