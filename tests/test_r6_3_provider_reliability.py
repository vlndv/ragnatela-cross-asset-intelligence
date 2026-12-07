from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ragnatela.live_providers import ReadOnlyHttpsTransport, ReadOnlyTransportError
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import DataQuality, MarketStatus, ObservationRecord, iso
from ragnatela.observatory_providers import ProviderBatch
from ragnatela.observatory_service import CollectorService
from ragnatela.observatory_storage import ObservatoryStore

T0 = datetime(2026, 12, 7, 6, tzinfo=UTC)


def _observation(run_id: str) -> ObservationRecord:
    return ObservationRecord(
        instrument="XAUUSD",
        source="OANDA_PRACTICE_CANDLES",
        source_symbol="XAU_USD",
        source_timestamp=T0 - timedelta(minutes=5),
        receipt_timestamp=T0,
        first_available_timestamp=T0,
        timeframe="M5",
        price_basis="MID_CANDLE_WITH_BID_ASK_CLOSE",
        value=Decimal(2000),
        unit="USD_PER_TROY_OUNCE",
        currency="USD",
        bid=Decimal("1999.9"),
        ask=Decimal("2000.1"),
        open=Decimal(1999),
        high=Decimal(2001),
        low=Decimal(1998),
        close=Decimal(2000),
        volume=Decimal(17),
        market_status=MarketStatus.OPEN,
        freshness_seconds=300,
        quality=DataQuality.QUALIFIED,
        quality_flags=("COMPLETED_CANDLE",),
        collection_run_id=run_id,
    )


class ScriptedOandaProvider:
    provider_id = "OANDA_PRACTICE_CANDLES"
    minimum_interval_seconds = 0.0

    def __init__(self, script: list[str]) -> None:
        self.script = list(script)
        self.ledger: list[dict[str, object]] = []
        self.calls = 0

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        self.calls += 1
        action = self.script.pop(0)
        failed = action == "504"
        self.ledger.append(
            {
                "request_id": f"fixture-{self.calls}",
                "provider": self.provider_id,
                "endpoint_class": "INSTRUMENT_CANDLES_XAU_USD",
                "http_method": "GET",
                "started_at": iso(as_of),
                "finished_at": iso(as_of + timedelta(seconds=5)),
                "outcome": "FAILED" if failed else "SUCCESS",
                "status_code": 504 if failed else 200,
                "record_count": 0 if failed else 1,
                "bytes_received": 128,
                "retry_count": 0,
                "rate_limit_state": "NOT_OBSERVED",
                "estimated_expenditure_usd": "0",
                "data_quality": "UNAVAILABLE" if failed else "QUALIFIED",
                "details": {"fixture": "R6_3_HTTP_504"},
            }
        )
        if failed:
            raise ReadOnlyTransportError("provider returned HTTP 504")
        return ProviderBatch(
            provider_id=self.provider_id,
            observations=(_observation(run_id),),
            next_cursor="CURSOR_AFTER_DURABLE_OBSERVATION",
            source_status="AVAILABLE",
        )

    def drain_request_ledger(self) -> tuple[dict[str, object], ...]:
        rows = tuple(self.ledger)
        self.ledger.clear()
        return rows


def _service(
    tmp_path: Path,
    provider: ScriptedOandaProvider,
    *,
    reconnect_attempts: int = 3,
    circuit_failure_threshold: int = 5,
    sleeper=lambda _seconds: None,
) -> tuple[ObservatoryConfig, CollectorService]:
    config = ObservatoryConfig(
        state_root=tmp_path,
        reconnect_attempts=reconnect_attempts,
        reconnect_base_seconds=1,
        circuit_failure_threshold=circuit_failure_threshold,
        circuit_reset_seconds=300,
    )
    return config, CollectorService(config, (provider,), clock=lambda: T0, sleeper=sleeper)


def test_single_http_504_retries_and_recovers_without_gap(tmp_path: Path) -> None:
    delays: list[float] = []
    provider = ScriptedOandaProvider(["504", "SUCCESS"])
    config, service = _service(tmp_path, provider, sleeper=delays.append)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"][provider.provider_id]["status"] == "SUCCESS"
        assert delays == [1]
        assert store.get_cursor(provider.provider_id) == "CURSOR_AFTER_DURABLE_OBSERVATION"
        assert store.connection.execute("SELECT COUNT(*) FROM data_gaps").fetchone()[0] == 0
        assert [row["retry_count"] for row in store.provider_requests()] == [0, 1]


def test_three_transient_504s_use_frozen_exponential_delays_then_succeed(tmp_path: Path) -> None:
    delays: list[float] = []
    provider = ScriptedOandaProvider(["504", "504", "504", "SUCCESS"])
    config, service = _service(tmp_path, provider, sleeper=delays.append)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"][provider.provider_id]["status"] == "SUCCESS"
        assert delays == [1, 2, 4]
        assert store.connection.execute("SELECT COUNT(*) FROM collection_runs WHERE status='FAILED'").fetchone()[0] == 0


def test_four_consecutive_504_attempts_exhaust_one_collection_and_open_gap(tmp_path: Path) -> None:
    provider = ScriptedOandaProvider(["504"] * 4)
    config, service = _service(tmp_path, provider)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"][provider.provider_id]["status"] == "FAILED"
        assert store.get_cursor(provider.provider_id) is None
        gap = dict(store.connection.execute("SELECT * FROM data_gaps").fetchone())
        assert gap["reason"] == "READONLYTRANSPORTERROR"
        assert gap["ended_at"] is None
        assert [row["retry_count"] for row in store.provider_requests()] == [0, 1, 2, 3]


def test_consecutive_exhausted_collections_recover_close_gaps_and_do_not_duplicate(tmp_path: Path) -> None:
    provider = ScriptedOandaProvider(["504"] * 8 + ["SUCCESS", "SUCCESS"])
    config, service = _service(tmp_path, provider)
    with ObservatoryStore(config.database_path) as store:
        assert service.run_once(store, as_of=T0)["providers"][provider.provider_id]["status"] == "FAILED"
        assert service.run_once(
            store, as_of=T0 + timedelta(minutes=1)
        )["providers"][provider.provider_id]["status"] == "FAILED"
        recovered = service.run_once(store, as_of=T0 + timedelta(minutes=2))
        assert recovered["providers"][provider.provider_id]["status"] == "SUCCESS"
        duplicate = service.run_once(store, as_of=T0 + timedelta(minutes=3))
        assert duplicate["providers"][provider.provider_id]["duplicates"] == 1
        assert store.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 1
        assert store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0] == 0


def test_five_exhausted_collections_open_circuit_until_frozen_reset(tmp_path: Path) -> None:
    provider = ScriptedOandaProvider(["504"] * 20 + ["SUCCESS"])
    config, service = _service(tmp_path, provider)
    with ObservatoryStore(config.database_path) as store:
        for minute in range(5):
            result = service.run_once(store, as_of=T0 + timedelta(minutes=minute))
            assert result["providers"][provider.provider_id]["status"] == "FAILED"
        blocked = service.run_once(store, as_of=T0 + timedelta(minutes=5))
        assert blocked["providers"][provider.provider_id]["status"] == "CIRCUIT_OPEN"
        restored = service.run_once(store, as_of=T0 + timedelta(minutes=9))
        assert restored["providers"][provider.provider_id]["status"] == "SUCCESS"


def test_cursor_does_not_advance_when_cursor_persistence_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = ScriptedOandaProvider(["SUCCESS"] * 4)
    config, service = _service(tmp_path, provider)

    def fail_cursor(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.OperationalError("R6_3_INJECTED_CURSOR_PERSISTENCE_FAILURE")

    monkeypatch.setattr(ObservatoryStore, "set_cursor", fail_cursor)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"][provider.provider_id]["status"] == "FAILED"
        assert store.get_cursor(provider.provider_id) is None
        assert store.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 1
        assert store.connection.execute("SELECT SUM(duplicate_count) FROM collection_runs").fetchone()[0] == 0


def test_transport_records_safe_gateway_diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        status = 504

        @staticmethod
        def getheader(name: str) -> str | None:
            return {"RequestID": "oanda-safe-correlation", "Retry-After": "3"}.get(name)

        @staticmethod
        def read(_limit: int) -> bytes:
            return b"gateway timeout"

    class Connection:
        closed = False

        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def request(self, method: str, target: str, *, headers: dict[str, str]) -> None:
            assert method == "GET"
            assert "apikey" not in target.lower()
            assert headers["Authorization"] == "Bearer fixture-secret"

        @staticmethod
        def getresponse() -> Response:
            return Response()

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr("ragnatela.live_providers.http.client.HTTPSConnection", Connection)
    transport = ReadOnlyHttpsTransport(
        provider="OANDA_PRACTICE_CANDLES",
        allowed_host="example.invalid",
        allowed_paths=frozenset({"/v3/instruments/XAU_USD/candles"}),
        authorization="Bearer fixture-secret",
    )
    with pytest.raises(ReadOnlyTransportError, match="HTTP 504"):
        transport.get(
            "/v3/instruments/XAU_USD/candles",
            {"granularity": "M5"},
            endpoint_class="INSTRUMENT_CANDLES_XAU_USD",
        )
    row = transport.drain_request_ledger()[0]
    serialized = json.dumps(row)
    assert "fixture-secret" not in serialized
    assert row["status_code"] == 504
    assert row["details"]["provider_request_id"] == "oanda-safe-correlation"
    assert row["details"]["failure_class"] == "UPSTREAM_GATEWAY_HTTP_STATUS"
    assert row["details"]["connection_reused"] is False
    assert row["details"]["request_duration_ms"] >= 0
