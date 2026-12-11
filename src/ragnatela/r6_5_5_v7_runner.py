"""Versioned entry point for the V7 application-level deadline contract."""

from functools import partial

from ragnatela.r6_5_1_runner import R655V7Protocol, authorization_draft, validate_authorization
from ragnatela.r6_5_1_runner import run_from_cli as _run

run_from_cli = partial(_run, protocol_type=R655V7Protocol)

__all__ = ["R655V7Protocol", "authorization_draft", "run_from_cli", "validate_authorization"]
