"""Explicit configuration-driven registry for qualified live providers."""

from __future__ import annotations

from collections.abc import Mapping
from os import environ

from ragnatela.live_providers import FederalReserveDdpProvider, OandaPracticeCandlesProvider
from ragnatela.observatory_providers import ObservatoryProvider


def _enabled(values: Mapping[str, str], name: str) -> bool:
    raw = values.get(name, "false").strip().lower()
    if raw not in {"true", "false", "1", "0", "yes", "no"}:
        raise ValueError(f"{name} must be an explicit boolean")
    return raw in {"true", "1", "yes"}


def configured_providers(environment: Mapping[str, str] | None = None) -> tuple[ObservatoryProvider, ...]:
    """Build only providers explicitly enabled by the operator.

    Credentials are read from the process environment and are never copied into
    configuration objects, cursors, logs, or the SQLite request ledger.
    """
    values = environ if environment is None else environment
    providers: list[ObservatoryProvider] = []
    if _enabled(values, "RAGNATELA_ENABLE_OANDA_PRACTICE"):
        token = values.get("RAGNATELA_OANDA_API_TOKEN", "")
        if not token:
            raise ValueError("RAGNATELA_OANDA_API_TOKEN is required when OANDA is enabled")
        providers.append(OandaPracticeCandlesProvider(token))
    if _enabled(values, "RAGNATELA_ENABLE_FEDERAL_RESERVE_H10"):
        providers.append(FederalReserveDdpProvider("H10"))
    if _enabled(values, "RAGNATELA_ENABLE_FEDERAL_RESERVE_H15"):
        providers.append(FederalReserveDdpProvider("H15"))
    return tuple(providers)


__all__ = ["configured_providers"]
