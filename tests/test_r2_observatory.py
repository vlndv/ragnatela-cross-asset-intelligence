from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ragnatela.columnar import (
    OptionalStorageDependencyUnavailable,
    duckdb_select,
    export_parquet_partition,
)
from ragnatela.historical_playback import replay_interval
from ragnatela.observatory_analytics import calculate_pair_relationships, persist_pair_relationships
from ragnatela.observatory_config import ObservatoryConfig, default_state_root
from ragnatela.observatory_contracts import (
    DataQuality,
    MarketStatus,
    ObservationRecord,
    RelationshipKind,
    RelationshipRecord,
)
from ragnatela.observatory_providers import ProviderBatch, StaticFixtureProvider
from ragnatela.observatory_service import (
    ActiveLeaseError,
    CircuitBreaker,
    CollectorService,
    ProcessLease,
    request_graceful_stop,
    resource_metrics,
)
from ragnatela.observatory_storage import SCHEMA_VERSION, ObservatoryStore
from ragnatela.prospective import mature_outcomes, register_event
from ragnatela.research_memory import answer_question, parse_question
from ragnatela.service_spec import linux_systemd_unit, windows_task_xml
from ragnatela.temporal_graph import TemporalGraph
from ragnatela.terminal_dashboard import (
    SCREENS,
    DashboardController,
    DashboardReader,
    DashboardScreen,
    create_textual_app,
    render_graph,
)

T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def observation(
    instrument: str,
    source_time: datetime,
    value: str,
    *,
    source: str = "TEST_SOURCE",
    receipt: datetime | None = None,
    run: str = "RUN_1",
) -> ObservationRecord:
    received = receipt or source_time
    return ObservationRecord(
        instrument=instrument,
        source=source,
        source_symbol=instrument,
        source_timestamp=source_time,
        receipt_timestamp=received,
        first_available_timestamp=received,
        timeframe="H1",
        price_basis="CLOSE",
        value=Decimal(value),
        unit="USD" if instrument in {"XAUUSD", "XAGUSD"} else "INDEX",
        currency="USD",
        market_status=MarketStatus.OPEN,
        freshness_seconds=0,
        quality=DataQuality.QUALIFIED,
        collection_run_id=run,
    )


def seed_pair(store: ObservatoryStore) -> None:
    for index, (gold, dollar) in enumerate((("100", "100"), ("101", "101"), ("103", "102"), ("102", "103"))):
        timestamp = T0 + timedelta(hours=index)
        assert store.insert_observation(observation("XAUUSD", timestamp, gold))
        assert store.insert_observation(observation("USD_INDEX_PROXY_FED_BROAD", timestamp, dollar))


def test_default_state_root_is_configurable(tmp_path: Path) -> None:
    root = default_state_root({"RAGNATELA_STATE_ROOT": str(tmp_path)})
    assert root == tmp_path.resolve()
    config = ObservatoryConfig(state_root=root)
    assert config.database_path.parent == root
    assert not config.database_path.exists()


def test_observation_contract_is_deterministic_and_rejects_future_receipt() -> None:
    first = observation("XAUUSD", T0, "2000")
    second = observation("XAUUSD", T0, "2000")
    assert first.record_id == second.record_id
    with pytest.raises(ValueError, match="first-available"):
        ObservationRecord(
            instrument="XAUUSD",
            source="TEST",
            source_symbol="XAU_USD",
            source_timestamp=T0,
            receipt_timestamp=T0,
            first_available_timestamp=T0 + timedelta(seconds=1),
            timeframe="M1",
            price_basis="CLOSE",
            value=Decimal(1),
            unit="USD",
        )


def test_store_deduplicates_and_recovers_cursor(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite3"
    row = observation("XAUUSD", T0, "2000")
    with ObservatoryStore(path) as store:
        assert store.insert_observation(row)
        assert not store.insert_observation(row)
        store.set_cursor("TEST_SOURCE", "DEFAULT", "17", T0)
        assert store.integrity_check() == "ok"
    with ObservatoryStore(path) as restarted:
        assert restarted.get_cursor("TEST_SOURCE") == "17"
        assert len(restarted.observations(instrument="XAUUSD")) == 1


def test_read_only_store_refuses_writes(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite3"
    with ObservatoryStore(path):
        pass
    with ObservatoryStore.open_read_only(path) as store, pytest.raises(PermissionError):
        store.insert_observation(observation("XAUUSD", T0, "1"))


def test_pre_release_schema_zero_migrates_deterministically(tmp_path: Path) -> None:
    import sqlite3

    path = tmp_path / "state.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE schema_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    connection.execute("INSERT INTO schema_meta VALUES('schema_version','0')")
    connection.commit()
    connection.close()
    with ObservatoryStore.open_maintenance(path) as store:
        assert store.connection.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()[0] == str(SCHEMA_VERSION)


def test_process_lease_is_exclusive_and_stale_recovery_is_explicit(tmp_path: Path) -> None:
    now = [T0]

    def clock() -> datetime:
        return now[0]

    first = ProcessLease(tmp_path / "lease.json", stale_seconds=10, clock=clock)
    first.acquire()
    with pytest.raises(ActiveLeaseError):
        ProcessLease(tmp_path / "lease.json", stale_seconds=10, clock=clock).acquire()
    now[0] += timedelta(seconds=11)
    recovered = ProcessLease(tmp_path / "lease.json", stale_seconds=10, clock=clock)
    recovered.acquire()
    assert list(tmp_path.glob("lease.json.stale.*"))
    recovered.release()
    assert not (tmp_path / "lease.json").exists()


def test_circuit_breaker_opens_and_resets() -> None:
    breaker = CircuitBreaker(2, 30)
    breaker.failure(T0)
    assert breaker.allow(T0)
    breaker.failure(T0)
    assert not breaker.allow(T0 + timedelta(seconds=29))
    assert breaker.allow(T0 + timedelta(seconds=30))


def test_service_persists_records_and_duplicate_collection_is_safe(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    provider = StaticFixtureProvider("TEST_SOURCE", (observation("XAUUSD", T0, "2000"),))
    service = CollectorService(
        config, (provider,), clock=lambda: T0 + timedelta(hours=1), sleeper=lambda _: None
    )
    with ObservatoryStore(config.database_path) as store:
        first = service.run_once(store, as_of=T0 + timedelta(hours=1))
        second = service.run_once(store, as_of=T0 + timedelta(hours=1))
        assert first["providers"]["TEST_SOURCE"]["inserted"] == 1
        assert second["providers"]["TEST_SOURCE"]["inserted"] == 0
        assert len(store.observations()) == 1
        assert store.service_status()["state"] == "RUNNING"


def test_continuous_service_honors_stop_request_while_between_polls(tmp_path: Path) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path,
        poll_seconds=30,
        heartbeat_seconds=1,
        lease_stale_seconds=10,
    )
    service = CollectorService(config, ())
    worker = threading.Thread(target=service.run_forever, daemon=True)
    worker.start()
    deadline = time.monotonic() + 5
    ready = False
    while time.monotonic() < deadline:
        if config.database_path.exists():
            try:
                with ObservatoryStore.open_read_only(config.database_path) as store:
                    ready = store.service_status()["state"] in {"STARTING", "RUNNING"}
            except sqlite3.OperationalError:
                ready = False
        if ready:
            break
        time.sleep(0.02)
    assert ready
    request_graceful_stop(config)
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert not config.lease_path.exists()
    with ObservatoryStore.open_read_only(config.database_path) as store:
        assert store.service_status()["state"] == "STOPPED"


class FailingProvider:
    provider_id = "FAIL_SOURCE"
    minimum_interval_seconds = 0.0

    def collect(self, **_: object) -> ProviderBatch:
        raise ConnectionError("offline")


class ClosedProvider:
    provider_id = "CLOSED_SOURCE"
    minimum_interval_seconds = 0.0

    def collect(self, **_: object) -> ProviderBatch:
        return ProviderBatch(
            provider_id=self.provider_id,
            observations=(),
            next_cursor=None,
            source_status="CLOSED",
            gap_reason="MARKET_CLOSED",
        )


def test_source_failure_records_gap_and_opens_circuit(tmp_path: Path) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path,
        reconnect_attempts=1,
        reconnect_base_seconds=0.001,
        circuit_failure_threshold=1,
    )
    service = CollectorService(config, (FailingProvider(),), clock=lambda: T0, sleeper=lambda _: None)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"]["FAIL_SOURCE"]["status"] == "FAILED"
        blocked = service.run_once(store, as_of=T0 + timedelta(seconds=1))
        assert blocked["providers"]["FAIL_SOURCE"]["status"] == "CIRCUIT_OPEN"
        assert store.connection.execute("SELECT COUNT(*) FROM data_gaps").fetchone()[0] == 1


def test_market_closure_is_a_gap_not_a_neutral_observation(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    service = CollectorService(config, (ClosedProvider(),), clock=lambda: T0, sleeper=lambda _: None)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
        assert result["providers"]["CLOSED_SOURCE"]["inserted"] == 0
        gap = store.connection.execute("SELECT reason FROM data_gaps").fetchone()
        assert gap[0] == "MARKET_CLOSED"
        assert store.observations() == []


def test_backup_restore_is_integrity_checked(tmp_path: Path) -> None:
    original = tmp_path / "original.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    with ObservatoryStore(original) as store:
        store.insert_observation(observation("XAUUSD", T0, "2000"))
        store.backup(backup)
    ObservatoryStore.restore(backup=backup, destination=restored)
    with ObservatoryStore.open_read_only(restored) as store:
        assert store.integrity_check() == "ok"
        assert len(store.observations()) == 1


def test_relationship_history_and_graph_are_append_only(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        seed_pair(store)
        records = persist_pair_relationships(
            store,
            left_instrument="XAUUSD",
            right_instrument="USD_INDEX_PROXY_FED_BROAD",
            start=T0,
            as_of=T0 + timedelta(hours=3),
            window="3H",
        )
        graph = TemporalGraph(store)
        edges = [graph.record(record) for record in records]
        assert any(record.kind is RelationshipKind.CORRELATION for record in records)
        assert any(edge is not None for edge in edges)
        first_snapshot = graph.snapshot(valid_at=T0 + timedelta(hours=3))
        assert first_snapshot["edges"]
        later = RelationshipRecord(
            kind=RelationshipKind.CORRELATION,
            left_instrument="XAUUSD",
            right_instrument="USD_INDEX_PROXY_FED_BROAD",
            as_of=T0 + timedelta(hours=4),
            available_at=T0 + timedelta(hours=4),
            window="3H",
            sample_count=3,
            algorithm_version="TEST_V2",
            value=Decimal("-0.2"),
            classification="OBSERVED_NEGATIVE",
            source_observation_ids=(),
            quality=DataQuality.QUALIFIED,
        )
        store.append_relationship(later)
        graph.record(later)
        assert len(store.relationships()) > len(records)
        assert len(graph.snapshot(valid_at=T0 + timedelta(hours=5))["edges"]) > len(first_snapshot["edges"])


def test_pair_analytics_require_compatible_intervals() -> None:
    left = [observation("XAUUSD", T0 + timedelta(hours=i), str(100 + i)).payload() for i in range(4)]
    right = [observation("US10Y", T0 + timedelta(hours=i), str(4 + i)).payload() for i in range(4)]
    for rows in (left, right):
        for row in rows:
            row["record_id"] = "a" * 64
    records = calculate_pair_relationships(
        left_rows=left,
        right_rows=right,
        left_instrument="XAUUSD",
        right_instrument="US10Y",
        as_of=T0 + timedelta(hours=3),
        window="3H",
    )
    correlation = next(row for row in records if row.kind is RelationshipKind.CORRELATION)
    assert correlation.sample_count == 3
    assert correlation.details["causal_claim"] is False


def test_prospective_outcomes_do_not_mature_early(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        event_id = register_event(
            store,
            event_type="DIVERGENCE",
            observed_at=T0,
            available_at=T0,
            registered_at=T0,
            input_snapshot={"gold": "UP", "dxy": "UP"},
            eligibility_version="PREDECLARED_V1",
            horizons_seconds=(3600,),
        )
        assert (
            mature_outcomes(
                store,
                as_of=T0 + timedelta(minutes=59),
                resolver=lambda *_: (Decimal(1), DataQuality.QUALIFIED, {}),
            )
            == []
        )
        matured = mature_outcomes(
            store,
            as_of=T0 + timedelta(hours=1),
            resolver=lambda *_: (Decimal("0.01"), DataQuality.QUALIFIED, {"source": "TEST"}),
        )
        assert matured == [
            {
                "event_id": event_id,
                "horizon_seconds": 3600,
                "status": "MATURED",
                "value": "0.01",
                "quality": "QUALIFIED",
            }
        ]


def test_missing_forward_outcome_is_recorded(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        register_event(
            store,
            event_type="DIVERGENCE",
            observed_at=T0,
            available_at=T0,
            registered_at=T0,
            input_snapshot={},
            eligibility_version="V1",
            horizons_seconds=(60,),
        )
        result = mature_outcomes(
            store,
            as_of=T0 + timedelta(minutes=1),
            resolver=lambda *_: (None, DataQuality.MISSING, {"reason": "NO_OBSERVATION"}),
        )
        assert result[0]["status"] == "MISSING"


def test_historical_playback_respects_first_available_time(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        delayed = observation("XAUUSD", T0, "2000", receipt=T0 + timedelta(hours=2))
        store.insert_observation(delayed)
        early = replay_interval(
            store, start=T0, end=T0 + timedelta(hours=1), known_at=T0 + timedelta(hours=1)
        )
        late = replay_interval(store, start=T0, end=T0 + timedelta(hours=1), known_at=T0 + timedelta(hours=2))
        assert early["observations"] == []
        assert len(late["observations"]) == 1


def test_deterministic_research_query_reports_sample_size(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        seed_pair(store)
        result = answer_question(
            store,
            "When gold rises while DXY also rises, what happened over the following 1 hour?",
            as_of=T0 + timedelta(hours=3),
        )
        assert result["target"] == "XAUUSD"
        assert result["sample_count"] >= 1
        assert "DESCRIPTIVE_NOT_CAUSAL" in result["limitations"]
        assert result["statistics"]["mean_return"] is not None


def test_research_question_requires_assets_and_horizon() -> None:
    with pytest.raises(ValueError, match="asset"):
        parse_question("What happened next?", as_of=T0)
    with pytest.raises(ValueError, match="horizon"):
        parse_question("When gold rises?", as_of=T0)


def test_dashboard_has_eight_stable_screens_and_navigation(tmp_path: Path) -> None:
    assert len(SCREENS) == 8
    controller = DashboardController()
    assert controller.select(6) is DashboardScreen.RELATIONSHIP_GRAPH
    assert controller.next() is DashboardScreen.RESEARCH
    assert controller.previous() is DashboardScreen.RELATIONSHIP_GRAPH
    with pytest.raises(ValueError):
        controller.select(9)
    reader = DashboardReader(tmp_path / "missing.sqlite3", clock=lambda: T0)
    assert reader.snapshot(DashboardScreen.OVERVIEW)["service"]["state"] == "NO_DATABASE"


def test_terminal_graph_renders_recorded_edges_without_random_layout() -> None:
    graph = {
        "nodes": [
            {"node_id": "gold", "label": "XAUUSD"},
            {"node_id": "dxy", "label": "USD_INDEX_PROXY_FED_BROAD"},
        ],
        "edges": [
            {
                "edge_type": "DIVERGED_FROM",
                "from_node_id": "gold",
                "to_node_id": "dxy",
                "attributes": {"value": "0.4", "quality": "STALE"},
            }
        ],
    }
    text = render_graph(graph)
    assert "[ XAUUSD ]" in text
    assert "DIVERGED_FROM" in text
    assert "[STALE]" in text
    assert "causal" in text


def test_textual_dashboard_navigation_smoke(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3"):
        pass
    app = create_textual_app(tmp_path / "state.sqlite3")

    async def exercise() -> None:
        async with app.run_test() as pilot:
            await pilot.press("6")
            assert app.controller.screen is DashboardScreen.RELATIONSHIP_GRAPH
            await pilot.press("right")
            assert app.controller.screen is DashboardScreen.RESEARCH

    asyncio.run(exercise())


def test_optional_parquet_dependency_is_explicit_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # This test only asserts the stable API. Environments with pyarrow installed
    # perform an empty, valid export; other environments report the exact extra.
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        try:
            path = export_parquet_partition(
                store, instrument="XAUUSD", start=T0, end=T0 + timedelta(hours=1), root=tmp_path / "parquet"
            )
        except OptionalStorageDependencyUnavailable as exc:
            assert "storage" in str(exc)
        else:
            assert path.suffix == ".parquet"


def test_optional_duckdb_query_is_read_only(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "state.sqlite3") as store:
        store.insert_observation(observation("XAUUSD", T0, "2000"))
        try:
            parquet = export_parquet_partition(
                store, instrument="XAUUSD", start=T0, end=T0, root=tmp_path / "parquet"
            )
            rows = duckdb_select(str(parquet), "SELECT instrument, value FROM observations")
        except OptionalStorageDependencyUnavailable as exc:
            assert "storage" in str(exc)
        else:
            assert rows == [{"instrument": "XAUUSD", "value": "2000"}]
            with pytest.raises(ValueError, match="read-only"):
                duckdb_select(str(parquet), "DELETE FROM observations")


def test_resource_metrics_are_bounded_and_observable(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path)
    config.ensure_directories()
    metrics = resource_metrics(config, queue_backlog=3)
    assert metrics["queue_backlog"] == 3
    assert metrics["queue_limit"] == 10_000
    assert metrics["disk_free_bytes"] > 0
    assert metrics["process_cpu_seconds"] >= 0
    assert metrics["process_memory_bytes"] is None or metrics["process_memory_bytes"] > 0
    assert metrics["pending_outcomes"] == 0
    assert metrics["failed_collection_runs"] == 0


def test_observatory_modules_contain_no_broker_execution_route() -> None:
    package = Path(__file__).parents[1] / "src" / "ragnatela"
    text = "\n".join(path.read_text(encoding="utf-8") for path in package.glob("*.py"))
    forbidden = ("submit_order(", "cancel_order(", "modify_position(", "place_order(")
    assert not any(token in text for token in forbidden)


def test_service_specs_are_generated_but_not_installed(tmp_path: Path) -> None:
    executable = tmp_path / "ragnatela.exe"
    windows = windows_task_xml(executable=executable, state_root=tmp_path, principal_id="S-1-5-21-1000")
    linux = linux_systemd_unit(executable=executable, state_root=tmp_path)
    assert "BootTrigger" not in windows and "<Triggers />" in windows
    assert "IgnoreNew" in windows and "S-1-5-21-1000" in windows
    assert "<ExecutionTimeLimit>PT25H</ExecutionTimeLimit>" in windows
    assert "observatory-run" in windows
    assert "Restart=on-failure" in linux and "NoNewPrivileges=true" in linux
    assert not list(tmp_path.glob("*.xml"))
    with pytest.raises(ValueError, match="LocalSystem"):
        windows_task_xml(executable=executable, state_root=tmp_path, principal_id="S-1-5-18")
