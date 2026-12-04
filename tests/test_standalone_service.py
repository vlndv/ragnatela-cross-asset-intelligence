from datetime import datetime, timezone
from http import HTTPStatus
import io
import json
import logging
import ast
from pathlib import Path

import pytest

from ragnatela.api import create_app, route_payload
from ragnatela.config import CONFIG_SCHEMA_VERSION, ServiceConfig
from ragnatela.intelligence import SCHEMA_VERSION, unavailable_snapshot
from ragnatela.logging_support import JsonFormatter
from ragnatela.security import REDACTED, redact


UTC = timezone.utc


def test_standalone_import_graph_has_no_ecosystem_or_execution_dependency():
    root = Path(__file__).resolve().parents[1] / "src" / "ragnatela"
    banned = {"pleroma", "belial", "demiurge", "gabriel", "cerberus", "nverse", "broker"}
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = {node.module.split(".")[0] for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom) and node.module}
        imports |= {name.name.split(".")[0] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for name in node.names}
        assert not imports & banned, path.name
    assert not any((root / name).exists() for name in ("orders.py", "execution.py", "broker.py"))


def test_unavailable_snapshot_is_explicit_and_deterministic():
    at = datetime(2026, 12, 1, 12, tzinfo=UTC)
    snapshot = unavailable_snapshot(
        snapshot_id="offline-unavailable",
        as_of=at,
        generated_at=at,
        missing_data=("NO_PROVIDER_CONFIGURED",),
    )
    assert snapshot.schema_version == SCHEMA_VERSION
    assert snapshot.data_quality_status == "UNAVAILABLE"
    assert snapshot.interpretive_classifications == ()
    assert snapshot.fingerprint == unavailable_snapshot(
        snapshot_id="offline-unavailable", as_of=at, generated_at=at,
        missing_data=("NO_PROVIDER_CONFIGURED",),
    ).fingerprint


def test_read_only_api_reports_capability_and_never_invents_analytics():
    assert route_payload("/v1/health")[0] is HTTPStatus.OK
    assert route_payload("/v1/sources")[0] is HTTPStatus.OK
    status, assets = route_payload("/v1/assets")
    assert status is HTTPStatus.OK and assets["assets"]
    for path in ("market-state", "relative-strength", "correlations", "divergences", "regimes"):
        status, payload = route_payload(f"/v1/{path}")
        assert status is HTTPStatus.SERVICE_UNAVAILABLE
        assert payload["classification"] == "UNKNOWN"


def test_wsgi_is_read_only_and_restart_stable():
    def call(app, method="GET"):
        receipt = {}
        def start(status, headers):
            receipt["status"] = status
            receipt["headers"] = headers
        body = b"".join(app({"REQUEST_METHOD": method, "PATH_INFO": "/v1/health"}, start))
        return receipt, body
    first = call(create_app())
    second = call(create_app())
    assert first == second
    receipt, body = call(create_app(), "POST")
    assert receipt["status"].startswith("405") and b"READ_ONLY" in body


def test_configuration_is_versioned_loopback_only_and_secret_free(monkeypatch):
    monkeypatch.delenv("RAGNATELA_DATA_ROOT", raising=False)
    monkeypatch.delenv("RAGNATELA_PORT", raising=False)
    monkeypatch.delenv("RAGNATELA_HOST", raising=False)
    config = ServiceConfig.from_environment()
    assert config.schema_version == CONFIG_SCHEMA_VERSION
    assert config.host == "127.0.0.1" and config.data_root is None
    with pytest.raises(ValueError, match="loopback"):
        ServiceConfig(host="0.0.0.0")
    monkeypatch.setenv("RAGNATELA_DATA_ROOT", "")
    assert ServiceConfig.from_environment().data_root is None


def test_recursive_credential_redaction():
    payload = {
        "provider": "EXAMPLE",
        "api_key": "sensitive",
        "nested": {"access_token": "sensitive", "instrument": "XAUUSD"},
        "rows": [{"account_id": "private"}],
    }
    safe = redact(payload)
    assert safe["api_key"] == REDACTED
    assert safe["nested"]["access_token"] == REDACTED
    assert safe["rows"][0]["account_id"] == REDACTED
    assert "sensitive" not in repr(safe) and "private" not in repr(safe)


def test_structured_logging_redacts_sensitive_fields():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("ragnatela.test")
    logger.handlers[:] = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.info("provider_unavailable", extra={"structured_fields": {"api_key": "sensitive"}})
    payload = json.loads(stream.getvalue())
    assert payload["event"] == "provider_unavailable"
    assert payload["fields"]["api_key"] == REDACTED
    assert "sensitive" not in stream.getvalue()
