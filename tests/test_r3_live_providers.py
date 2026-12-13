from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ragnatela.historical_playback import replay_interval
from ragnatela.live_processing import LiveRelationshipProcessor
from ragnatela.live_providers import (
    FederalReserveDdpProvider,
    OandaPracticeCandlesProvider,
    ReadOnlyHttpsTransport,
    ReadOnlyTransportError,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_service import CollectorService
from ragnatela.observatory_storage import SCHEMA_VERSION, ObservatoryStore
from ragnatela.provider_registry import configured_providers
from ragnatela.terminal_dashboard import DashboardReader, DashboardScreen

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


class FakeTransport:
    def __init__(self, payloads: list[bytes]) -> None:
        self.payloads = list(payloads)
        self.calls: list[tuple[str, dict[str, str], str]] = []
        self.ledger: list[dict[str, object]] = []

    def get(self, path: str, query: dict[str, str], *, endpoint_class: str,
            retry_count: int = 0) -> tuple[bytes, int]:
        self.calls.append((path, query, endpoint_class))
        self.ledger.append({
            "request_id": f"request-{len(self.calls)}", "provider": "FAKE",
            "endpoint_class": endpoint_class, "http_method": "GET",
            "started_at": NOW.isoformat().replace("+00:00", "Z"),
            "finished_at": NOW.isoformat().replace("+00:00", "Z"),
            "outcome": "SUCCESS", "status_code": 200, "record_count": 0,
            "bytes_received": len(self.payloads[0]), "retry_count": retry_count,
            "rate_limit_state": "NOT_OBSERVED", "estimated_expenditure_usd": "0",
            "data_quality": "PENDING_PARSE", "details": {},
        })
        return self.payloads.pop(0), 200

    def finish_request(self, *, record_count: int, data_quality: str) -> None:
        self.ledger[-1]["record_count"] = record_count
        self.ledger[-1]["data_quality"] = data_quality

    def drain_request_ledger(self):
        rows = tuple(self.ledger)
        self.ledger.clear()
        return rows


def oanda_payload(symbol: str, values: list[str]) -> bytes:
    candles = []
    for index, value in enumerate(values):
        price = float(value)
        candles.append({
            "complete": True,
            "time": (NOW - timedelta(minutes=5 * (len(values) - index))).isoformat().replace("+00:00", "Z"),
            "volume": 17,
            "mid": {"o": str(price - 1), "h": str(price + 1), "l": str(price - 2), "c": value},
            "bid": {"o": str(price - 1.1), "h": str(price + .9), "l": str(price - 2.1), "c": str(price - .1)},
            "ask": {"o": str(price - .9), "h": str(price + 1.1), "l": str(price - 1.9), "c": str(price + .1)},
        })
    return json.dumps({"instrument": symbol, "candles": candles}).encode()


def test_transport_rejects_every_non_allowlisted_route() -> None:
    transport = ReadOnlyHttpsTransport(
        provider="TEST", allowed_host="example.invalid", allowed_paths=frozenset({"/read-only"}),
    )
    with pytest.raises(ReadOnlyTransportError, match="allow-list"):
        transport.get("/v3/accounts/a/orders", {}, endpoint_class="FORBIDDEN")
    assert transport.drain_request_ledger() == ()


def test_oanda_parser_preserves_authentic_bid_ask_and_tick_volume() -> None:
    transport = FakeTransport([oanda_payload("XAU_USD", ["2000"]), oanda_payload("XAG_USD", ["25"])])
    provider = OandaPracticeCandlesProvider("secret", transport=transport, clock=lambda: NOW)
    batch = provider.collect(cursor=None, as_of=NOW, run_id="run")
    assert [row.instrument for row in batch.observations] == ["XAUUSD", "XAGUSD"]
    gold = batch.observations[0]
    assert gold.bid < gold.value < gold.ask
    assert gold.volume == 17
    assert "VOLUME_IS_PROVIDER_PRICE_COUNT_NOT_CENTRALIZED_VOLUME" in gold.quality_flags
    assert all(call[1]["price"] == "MBA" for call in transport.calls)
    assert all(call[0].endswith("/candles") for call in transport.calls)


def test_oanda_cursor_prevents_replayed_page_duplicates() -> None:
    payloads = [oanda_payload("XAU_USD", ["2000"]), oanda_payload("XAG_USD", ["25"])]
    first_transport = FakeTransport(payloads.copy())
    first = OandaPracticeCandlesProvider("secret", transport=first_transport, clock=lambda: NOW).collect(
        cursor=None, as_of=NOW, run_id="one",
    )
    second = OandaPracticeCandlesProvider(
        "secret", transport=FakeTransport(payloads.copy()), clock=lambda: NOW,
    ).collect(
        cursor=first.next_cursor, as_of=NOW, run_id="two",
    )
    assert len(first.observations) == 2
    assert second.observations == ()


H10 = b'''"Series Description","Nominal Broad Dollar Index"\n"Unit:","Index:_1997_Jan_100"\n"Multiplier:","1"\n"Currency:","NA"\n"Unique Identifier: ","H10/H10/JRXWTFB_N.B"\n"Time Period","JRXWTFB_N.B"\n2026-12-01,124.1\n2026-12-02,ND\n'''
H15 = b'''"Series Description","2Y","10Y"\n"Unit:","Percent:_Per_Year","Percent:_Per_Year"\n"Multiplier:","1","1"\n"Currency:","NA","NA"\n"Unique Identifier: ","H15/H15/RIFLGFCY02_N.B","H15/H15/RIFLGFCY10_N.B"\n"Time Period","RIFLGFCY02_N.B","RIFLGFCY10_N.B"\n2026-12-01,4.8,5.0\n2026-12-02,4.9,5.1\n'''


@pytest.mark.parametrize(("release", "payload", "instruments"), [
    ("H10", H10, {"USD_INDEX_PROXY_FED_BROAD"}),
    ("H15", H15, {"US02Y", "US10Y"}),
])
def test_federal_reserve_daily_parser_is_delayed_not_intraday(
    release: str, payload: bytes, instruments: set[str],
) -> None:
    provider = FederalReserveDdpProvider(release, transport=FakeTransport([payload]), clock=lambda: NOW)
    batch = provider.collect(cursor=None, as_of=NOW, run_id="run")
    assert {row.instrument for row in batch.observations} == instruments
    assert all(row.timeframe == "D1" for row in batch.observations)
    assert all("NOT_INTRADAY" in row.quality_flags for row in batch.observations)
    assert all(row.first_available_timestamp == NOW for row in batch.observations)


def test_provider_registry_requires_explicit_enablement_and_token() -> None:
    assert configured_providers({}) == ()
    with pytest.raises(ValueError, match="TOKEN"):
        configured_providers({"RAGNATELA_ENABLE_OANDA_PRACTICE": "true"})
    providers = configured_providers({
        "RAGNATELA_ENABLE_FEDERAL_RESERVE_H10": "true",
        "RAGNATELA_ENABLE_FEDERAL_RESERVE_H15": "true",
    })
    assert [provider.provider_id for provider in providers] == [
        "FEDERAL_RESERVE_BOARD_H10", "FEDERAL_RESERVE_BOARD_H15",
    ]


def test_schema_migrates_v1_without_discarding_observations(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite3"
    with ObservatoryStore(path) as store, store.transaction() as connection:
        connection.execute("UPDATE schema_meta SET value='1' WHERE key='schema_version'")
    with ObservatoryStore.open_maintenance(path) as migrated:
        assert int(migrated.connection.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()[0]) == SCHEMA_VERSION
        assert migrated.connection.execute(
            "SELECT name FROM sqlite_master WHERE name='provider_requests'"
        ).fetchone() is not None


def test_service_persists_redacted_network_ledger_and_restart_cadence(tmp_path: Path) -> None:
    transport = FakeTransport([H10])
    provider = FederalReserveDdpProvider("H10", transport=transport, clock=lambda: NOW)
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    with ObservatoryStore(config.database_path) as store:
        first = CollectorService(config, (provider,), clock=lambda: NOW).run_once(store, as_of=NOW)
        assert first["providers"][provider.provider_id]["inserted"] == 1
        ledger = store.provider_requests()
        assert ledger[0]["http_method"] == "GET"
        assert ledger[0]["estimated_expenditure_usd"] == "0"
        assert "token" not in json.dumps(ledger).lower()
    with ObservatoryStore(config.database_path) as store:
        restarted = CollectorService(config, (provider,), clock=lambda: NOW + timedelta(minutes=1))
        second = restarted.run_once(store, as_of=NOW + timedelta(minutes=1))
        assert second["providers"][provider.provider_id]["status"] == "RATE_LIMITED"
        assert store.service_status()["started_at"] == "2026-12-04T12:01:00.000000Z"


def test_processor_persists_only_synchronized_pair_and_graph(tmp_path: Path) -> None:
    transport = FakeTransport([
        oanda_payload("XAU_USD", ["2000", "2001", "2003", "2002", "2005"]),
        oanda_payload("XAG_USD", ["25", "25.1", "25.2", "25.0", "25.4"]),
    ])
    provider = OandaPracticeCandlesProvider("secret", transport=transport, clock=lambda: NOW)
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    service = CollectorService(
        config, (provider,), processor=LiveRelationshipProcessor(), clock=lambda: NOW,
    )
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=NOW)
        assert result["processing"]["relationships_inserted"] >= 2
        assert store.relationships(kind="CORRELATION")[0]["sample_count"] >= 3
        assert store.graph_snapshot(valid_at=NOW, known_at=NOW)["edges"]


def test_dashboard_and_playback_expose_real_records_and_gaps(tmp_path: Path) -> None:
    transport = FakeTransport([H10])
    provider = FederalReserveDdpProvider("H10", transport=transport, clock=lambda: NOW)
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    with ObservatoryStore(config.database_path) as store:
        CollectorService(config, (provider,), clock=lambda: NOW).run_once(store, as_of=NOW)
        store.record_gap(
            gap_id="gap", provider=provider.provider_id, instrument=None,
            started_at=NOW - timedelta(hours=1), ended_at=NOW, reason="TEST_OUTAGE",
            recorded_at=NOW,
        )
        playback = replay_interval(
            store, start=NOW - timedelta(days=5), end=NOW, known_at=NOW,
        )
        assert playback["data_gaps"][0]["reason"] == "TEST_OUTAGE"
    reader = DashboardReader(config.database_path, clock=lambda: NOW)
    assets = reader.snapshot(DashboardScreen.ASSETS)
    assert assets["latest"]["USD_INDEX_PROXY_FED_BROAD"]["source"] == provider.provider_id
    health = reader.snapshot(DashboardScreen.SOURCES_HEALTH)
    assert health["requests"] and health["gaps"]
