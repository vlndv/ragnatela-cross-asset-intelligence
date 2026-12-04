from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ragnatela.credential_config import (
    DEFAULT_WINDOWS_TARGET,
    CredentialConfigurationError,
    CredentialSource,
    SecretMaterial,
    load_oanda_credential,
)
from ragnatela.live_providers import OandaPracticeCandlesProvider, ReadOnlyTransportError
from ragnatela.provider_check import check_oanda_read_only
from ragnatela.provider_registry import configured_providers

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


class FakeTransport:
    def __init__(self) -> None:
        self.ledger: list[dict[str, object]] = []

    def get(self, path, query, *, endpoint_class, retry_count=0):
        symbol = "XAU_USD" if "XAU_USD" in path else "XAG_USD"
        value = "2000" if symbol == "XAU_USD" else "25"
        candle = {
            "complete": True,
            "time": (NOW - timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
            "volume": 10,
            "mid": {"o": value, "h": value, "l": value, "c": value},
            "bid": {"o": value, "h": value, "l": value, "c": value},
            "ask": {"o": value, "h": value, "l": value, "c": value},
        }
        payload = json.dumps({"instrument": symbol, "candles": [candle]}).encode()
        self.ledger.append({
            "endpoint_class": endpoint_class,
            "http_method": "GET",
            "estimated_expenditure_usd": "0",
            "record_count": 0,
            "data_quality": "PENDING_PARSE",
        })
        return payload, 200

    def finish_request(self, *, record_count, data_quality):
        self.ledger[-1].update(record_count=record_count, data_quality=data_quality)

    def drain_request_ledger(self):
        rows = tuple(self.ledger)
        self.ledger.clear()
        return rows


def test_process_environment_credential_is_explicit_and_repr_safe() -> None:
    material = load_oanda_credential({
        "RAGNATELA_OANDA_CREDENTIAL_SOURCE": "PROCESS_ENVIRONMENT",
        "RAGNATELA_OANDA_API_TOKEN": "SYNTHETIC_TEST_VALUE",
    })
    assert material is not None
    assert material.source_type is CredentialSource.PROCESS_ENVIRONMENT
    assert material.value == "SYNTHETIC_TEST_VALUE"
    assert "SYNTHETIC_TEST_VALUE" not in repr(material)


def test_windows_credential_source_reads_only_exact_ragnatela_target() -> None:
    targets: list[str] = []
    material = load_oanda_credential(
        {
            "RAGNATELA_OANDA_CREDENTIAL_SOURCE": "WINDOWS_CREDENTIAL_MANAGER",
            "RAGNATELA_OANDA_CREDENTIAL_TARGET": DEFAULT_WINDOWS_TARGET,
        },
        windows_reader=lambda target: targets.append(target) or "SYNTHETIC_TEST_VALUE",
    )
    assert targets == [DEFAULT_WINDOWS_TARGET]
    assert material is not None
    assert material.source_type is CredentialSource.WINDOWS_CREDENTIAL_MANAGER
    with pytest.raises(CredentialConfigurationError, match="RAGNATELA-specific"):
        load_oanda_credential(
            {
                "RAGNATELA_OANDA_CREDENTIAL_SOURCE": "WINDOWS_CREDENTIAL_MANAGER",
                "RAGNATELA_OANDA_CREDENTIAL_TARGET": "OTHER_PROJECT/SECRET",
            },
            windows_reader=lambda _target: "must-not-be-read",
        )


def test_no_implicit_fallback_or_secret_search() -> None:
    assert load_oanda_credential({}) is None
    assert load_oanda_credential(
        {"RAGNATELA_OANDA_CREDENTIAL_SOURCE": "WINDOWS_CREDENTIAL_MANAGER"},
        windows_reader=lambda target: None if target == DEFAULT_WINDOWS_TARGET else "unexpected",
    ) is None
    with pytest.raises(CredentialConfigurationError, match="unsupported"):
        load_oanda_credential({"RAGNATELA_OANDA_CREDENTIAL_SOURCE": "AUTO_DISCOVER"})


def test_registry_accepts_existing_process_environment_contract() -> None:
    providers = configured_providers({
        "RAGNATELA_ENABLE_OANDA_PRACTICE": "true",
        "RAGNATELA_OANDA_CREDENTIAL_SOURCE": "PROCESS_ENVIRONMENT",
        "RAGNATELA_OANDA_API_TOKEN": "SYNTHETIC_TEST_VALUE",
    })
    assert [provider.provider_id for provider in providers] == ["OANDA_PRACTICE_CANDLES"]


def test_provider_check_reports_only_secret_safe_fields() -> None:
    transport = FakeTransport()

    def provider_factory(token: str):
        assert token == "SYNTHETIC_TEST_VALUE"
        return OandaPracticeCandlesProvider(token, count=3, transport=transport, clock=lambda: NOW)

    result = check_oanda_read_only(
        environment={},
        clock=lambda: NOW,
        credential_loader=lambda _environment: SecretMaterial(
            CredentialSource.PROCESS_ENVIRONMENT,
            "SYNTHETIC_TEST_VALUE",
        ),
        provider_factory=provider_factory,
    )
    assert result == {
        "schema": "RAGNATELA_OANDA_PROVIDER_CHECK_V1",
        "credential_present": "YES",
        "credential_source_type": "PROCESS_ENVIRONMENT",
        "environment": "OANDA_PRACTICE",
        "authentication_result": "PASS",
        "xauusd_entitlement": "PASS",
        "xagusd_entitlement": "PASS",
        "endpoint_qualification": "PASS",
        "error_classification": None,
        "verification_timestamp": "2026-12-04T12:00:00.000000Z",
    }
    serialized = json.dumps(result)
    assert "SYNTHETIC_TEST_VALUE" not in serialized
    assert "token" not in serialized.lower()


def test_provider_check_fails_closed_without_credential() -> None:
    result = check_oanda_read_only(
        environment={},
        clock=lambda: NOW,
        credential_loader=lambda _environment: None,
    )
    assert result["credential_present"] == "NO"
    assert result["credential_source_type"] == "PROCESS_ENVIRONMENT"
    assert result["authentication_result"] == "NOT_ATTEMPTED"
    assert result["error_classification"] == "CONFIGURATION_NOT_PRESENT"


def test_provider_check_classifies_invalid_secret_selector_without_traceback() -> None:
    result = check_oanda_read_only(
        environment={"RAGNATELA_OANDA_CREDENTIAL_SOURCE": "AUTO_DISCOVER"},
        clock=lambda: NOW,
    )
    assert result["credential_present"] == "NO"
    assert result["error_classification"] == "CONFIGURATION_MISMATCH"


def test_provider_check_redacts_authentication_failure() -> None:
    class Rejected:
        def collect(self, **_kwargs):
            raise ReadOnlyTransportError("provider returned HTTP 401")

    result = check_oanda_read_only(
        environment={},
        clock=lambda: NOW,
        credential_loader=lambda _environment: SecretMaterial(
            CredentialSource.PROCESS_ENVIRONMENT,
            "SYNTHETIC_TEST_VALUE",
        ),
        provider_factory=lambda _token: Rejected(),
    )
    assert result["authentication_result"] == "FAIL"
    assert result["error_classification"] == "CREDENTIAL_REJECTED_BY_PROVIDER"
    assert "SYNTHETIC_TEST_VALUE" not in json.dumps(result)


def test_credential_modules_contain_no_execution_or_cross_project_discovery() -> None:
    package = Path(__file__).parents[1] / "src" / "ragnatela"
    text = "\n".join(
        (package / name).read_text(encoding="utf-8")
        for name in ("credential_config.py", "provider_check.py")
    )
    forbidden = (
        "submit_order(",
        "cancel_order(",
        "close_position(",
        "glob(",
        "rglob(",
        "shell history",
        "PLEROMA",
        "BELIAL",
    )
    assert not any(term in text for term in forbidden)
