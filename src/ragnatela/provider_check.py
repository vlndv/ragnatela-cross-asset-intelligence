"""Secret-safe bounded provider diagnostics."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from ragnatela.credential_config import (
    CredentialConfigurationError,
    CredentialSource,
    SecretMaterial,
    load_oanda_credential,
)
from ragnatela.live_providers import OandaPracticeCandlesProvider, ReadOnlyTransportError
from ragnatela.observatory_contracts import iso


def _classification(error: Exception) -> str:
    message = str(error)
    if isinstance(error, ReadOnlyTransportError):
        if "HTTP 401" in message:
            return "CREDENTIAL_REJECTED_BY_PROVIDER"
        if "HTTP 403" in message or "HTTP 404" in message:
            return "ENTITLEMENT_UNAVAILABLE"
        return "PROVIDER_UNAVAILABLE"
    if isinstance(error, (TimeoutError, OSError)):
        return "PROVIDER_UNAVAILABLE"
    return "UNKNOWN"


def check_oanda_read_only(
    *,
    environment: Mapping[str, str] | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    credential_loader: Callable[[Mapping[str, str] | None], SecretMaterial | None] = load_oanda_credential,
    provider_factory: Callable[[str], OandaPracticeCandlesProvider] | None = None,
) -> dict[str, Any]:
    verified_at = clock().astimezone(UTC)
    values = os.environ if environment is None else environment
    selected_source = values.get(
        "RAGNATELA_OANDA_CREDENTIAL_SOURCE",
        CredentialSource.PROCESS_ENVIRONMENT.value,
    ).strip().upper()
    base: dict[str, Any] = {
        "schema": "RAGNATELA_OANDA_PROVIDER_CHECK_V1",
        "credential_present": "NO",
        "credential_source_type": selected_source,
        "environment": "OANDA_PRACTICE",
        "authentication_result": "NOT_ATTEMPTED",
        "xauusd_entitlement": "NOT_TESTED",
        "xagusd_entitlement": "NOT_TESTED",
        "endpoint_qualification": "NOT_TESTED",
        "error_classification": "CONFIGURATION_NOT_PRESENT",
        "verification_timestamp": iso(verified_at),
    }
    try:
        material = credential_loader(environment)
    except CredentialConfigurationError:
        base["error_classification"] = "CONFIGURATION_MISMATCH"
        return base
    if material is None:
        return base
    base["credential_present"] = "YES"
    base["credential_source_type"] = material.source_type.value
    base["error_classification"] = None
    provider = (
        provider_factory(material.value)
        if provider_factory is not None
        else OandaPracticeCandlesProvider(material.value, count=3, clock=clock)
    )
    try:
        batch = provider.collect(cursor=None, as_of=verified_at, run_id=f"PROVIDER_CHECK_{uuid4().hex}")
        ledger = provider.transport.drain_request_ledger()
        instruments = {row.instrument for row in batch.observations}
        endpoints = {str(row["endpoint_class"]) for row in ledger}
        qualified_endpoints = {
            "INSTRUMENT_CANDLES_XAU_USD",
            "INSTRUMENT_CANDLES_XAG_USD",
        }
        base.update({
            "authentication_result": "PASS",
            "xauusd_entitlement": "PASS" if "XAUUSD" in instruments else "NO_COMPLETED_CANDLE",
            "xagusd_entitlement": "PASS" if "XAGUSD" in instruments else "NO_COMPLETED_CANDLE",
            "endpoint_qualification": "PASS" if (
                endpoints == qualified_endpoints
                and all(row["http_method"] == "GET" for row in ledger)
                and all(str(row["estimated_expenditure_usd"]) == "0" for row in ledger)
            ) else "FAIL",
            "error_classification": None,
        })
    except Exception as exc:  # noqa: BLE001 - provider boundary returns a redacted classification
        base.update({
            "authentication_result": "FAIL",
            "error_classification": _classification(exc),
        })
    return base


__all__ = ["check_oanda_read_only"]
