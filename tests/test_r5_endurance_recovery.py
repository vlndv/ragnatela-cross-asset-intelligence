from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ragnatela.endurance import (
    BOUNDED_AUTHORIZATION,
    SOAK_AUTHORIZATION,
    EndurancePlan,
    FaultInjectingProvider,
    run_bounded_endurance,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import DataQuality, MarketStatus, ObservationRecord
from ragnatela.observatory_providers import ProviderBatch, StaticFixtureProvider
from ragnatela.observatory_service import CollectorService, ProcessLease, resource_metrics
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.operational_monitoring import (
    HEALTH_STATES,
    classify_operational_health,
    evaluate_operational_health,
    persist_alerts,
)
from ragnatela.service_spec import windows_task_xml

T0 = datetime(2026, 12, 4, 12, tzinfo=UTC)


class FakeTime:
    def __init__(self) -> None:
        self.elapsed = 0.0

    def monotonic(self) -> float:
        return self.elapsed

    def clock(self) -> datetime:
        return T0 + timedelta(seconds=self.elapsed)

    def sleep(self, seconds: float) -> None:
        self.elapsed += seconds


class RepeatProvider:
    provider_id = "TEST_REPEAT"
    minimum_interval_seconds = 0.0

    def __init__(self, row: ObservationRecord) -> None:
        self.row = row

    def collect(self, **_kwargs) -> ProviderBatch:
        return ProviderBatch(self.provider_id, (self.row,), "unchanged")


def observation() -> ObservationRecord:
    return ObservationRecord(
        instrument="XAUUSD",
        source="TEST_REPEAT",
        source_symbol="XAU_USD",
        source_timestamp=T0,
        receipt_timestamp=T0,
        first_available_timestamp=T0,
        timeframe="M5",
        price_basis="MID_CLOSE",
        value=Decimal(2000),
        unit="USD",
        market_status=MarketStatus.OPEN,
        quality=DataQuality.QUALIFIED,
        collection_run_id="R5_TEST",
    )


def plan(**changes) -> EndurancePlan:
    values = {
        "run_id": "r5-test",
        "duration_seconds": 2.0,
        "poll_seconds": 0.5,
        "sample_seconds": 0.5,
        "checkpoint_seconds": 1.0,
        "authorization": BOUNDED_AUTHORIZATION,
        "expected_provider_ids": ("TEST_EMPTY",),
    }
    values.update(changes)
    return EndurancePlan(**values)


def test_authorization_and_duration_are_frozen() -> None:
    with pytest.raises(PermissionError, match=BOUNDED_AUTHORIZATION):
        plan(authorization="yes")
    with pytest.raises(ValueError, match="four hours"):
        plan(duration_seconds=14_401)
    with pytest.raises(PermissionError, match=SOAK_AUTHORIZATION):
        plan(duration_seconds=86_400)
    assert plan(duration_seconds=86_400, authorization=SOAK_AUTHORIZATION).duration_seconds == 86_400
    with pytest.raises(ValueError, match="zero"):
        plan(expenditure_ceiling_usd=Decimal("0.01"))


def test_harness_uses_monotonic_elapsed_and_writes_checkpoints(tmp_path: Path) -> None:
    fake = FakeTime()
    provider = StaticFixtureProvider("TEST_EMPTY", ())
    state = tmp_path / "state"
    evidence = tmp_path / "private-evidence"
    summary = run_bounded_endurance(
        plan=plan(),
        config=ObservatoryConfig(
            state_root=state,
            poll_seconds=0.5,
            heartbeat_seconds=0.1,
            lease_stale_seconds=2,
            reconnect_attempts=0,
        ),
        providers=(provider,),
        evidence_root=evidence,
        clock=fake.clock,
        monotonic=fake.monotonic,
        sleeper=fake.sleep,
    )
    assert summary["actual_elapsed_seconds"] == 2.0
    assert summary["full_duration_completed"] is True
    assert summary["collection_cycles"] == 4
    assert summary["sqlite_integrity"] == "ok"
    assert summary["classification"] == "FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL"
    ledger = json.loads((evidence / "FOUR_HOUR_EXECUTION_LEDGER.json").read_text(encoding="utf-8"))
    assert [row["state"] for row in ledger["timeline"]] == [
        "RUNNING",
        "STOP_REQUESTED",
        "FINAL_CHECKPOINT",
        "STOPPED",
    ]
    assert (evidence / "FOUR_HOUR_RESOURCE_PROFILE.csv").is_file()
    assert (evidence / "FOUR_HOUR_HEALTH_TIMELINE.csv").is_file()
    assert (evidence / "FOUR_HOUR_SOURCE_COVERAGE.csv").is_file()
    assert not (state / "collector.lease.json").exists()


def test_injected_provider_failure_is_bounded_and_recovers(tmp_path: Path) -> None:
    delegate = StaticFixtureProvider("TEST_PROVIDER", ())
    provider = FaultInjectingProvider(delegate, frozenset({1}))
    config = ObservatoryConfig(
        state_root=tmp_path,
        reconnect_attempts=0,
        circuit_failure_threshold=2,
        heartbeat_seconds=1,
        lease_stale_seconds=5,
    )
    with ObservatoryStore(config.database_path) as store:
        service = CollectorService(config, (provider,), clock=lambda: T0)
        first = service.run_once(store, as_of=T0)
        second = service.run_once(store, as_of=T0 + timedelta(seconds=1))
        assert first["providers"]["TEST_PROVIDER"]["status"] == "FAILED"
        assert second["providers"]["TEST_PROVIDER"]["status"] == "SUCCESS"
        assert store.integrity_check() == "ok"
        assert (
            store.connection.execute("SELECT COUNT(*) FROM collection_runs WHERE status='FAILED'").fetchone()[
                0
            ]
            == 1
        )
        assert (
            store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0]
            == 0
        )


def test_circuit_breaker_blocks_then_recovers_and_closes_outage(tmp_path: Path) -> None:
    delegate = StaticFixtureProvider("TEST_PROVIDER", ())
    provider = FaultInjectingProvider(delegate, frozenset({1, 2}))
    times = [T0]
    config = ObservatoryConfig(
        state_root=tmp_path,
        reconnect_attempts=0,
        circuit_failure_threshold=2,
        circuit_reset_seconds=1,
        heartbeat_seconds=1,
        lease_stale_seconds=5,
    )
    with ObservatoryStore(config.database_path) as store:
        service = CollectorService(config, (provider,), clock=lambda: times[0])
        first = service.run_once(store, as_of=times[0])
        times[0] += timedelta(milliseconds=100)
        second = service.run_once(store, as_of=times[0])
        times[0] += timedelta(milliseconds=100)
        blocked = service.run_once(store, as_of=times[0])
        assert first["providers"]["TEST_PROVIDER"]["status"] == "FAILED"
        assert second["providers"]["TEST_PROVIDER"]["status"] == "FAILED"
        assert blocked["providers"]["TEST_PROVIDER"]["status"] == "CIRCUIT_OPEN"
        assert (
            store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0]
            == 2
        )
        times[0] += timedelta(seconds=1)
        recovered = service.run_once(store, as_of=times[0])
        assert recovered["providers"]["TEST_PROVIDER"]["status"] == "SUCCESS"
        assert (
            store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0]
            == 0
        )


def test_duplicate_observation_is_rejected_without_cursor_regression(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=0)
    provider = RepeatProvider(observation())
    with ObservatoryStore(config.database_path) as store:
        service = CollectorService(config, (provider,), clock=lambda: T0)
        first = service.run_once(store, as_of=T0)
        second = service.run_once(store, as_of=T0 + timedelta(seconds=1))
        assert first["providers"][provider.provider_id]["inserted"] == 1
        assert second["providers"][provider.provider_id]["duplicates"] == 1
        assert store.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 1
        assert store.get_cursor(provider.provider_id) == "unchanged"


def test_health_state_transitions_and_alert_deduplication(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite3"
    with ObservatoryStore(path) as store:
        assert HEALTH_STATES == {
            "HEALTHY",
            "DEGRADED",
            "SOURCE_UNAVAILABLE",
            "MARKET_CLOSED",
            "STALE",
            "RECOVERING",
            "SUSPENDED",
            "STOPPED",
            "CRASHED",
            "OWNERSHIP_LOST",
            "UNKNOWN",
        }
        assert classify_operational_health(store, now=T0)["status"] == "STOPPED"
        first = evaluate_operational_health(store, now=T0, database_path=path)
        second = evaluate_operational_health(store, now=T0 + timedelta(seconds=1), database_path=path)
        assert persist_alerts(store, first) == 1
        assert persist_alerts(store, second) == 0
        assert store.connection.execute("SELECT COUNT(*) FROM operational_alerts").fetchone()[0] == 1
        store.heartbeat(
            service_id="RAGNATELA_COLLECTOR",
            process_id=1,
            started_at=T0,
            heartbeat_at=T0,
            state="RUNNING",
            metrics={"queue_backlog": 0, "queue_limit": 10},
        )
        assert classify_operational_health(store, now=T0)["status"] == "HEALTHY"
        assert (
            classify_operational_health(store, now=T0 + timedelta(minutes=3), heartbeat_stale_seconds=120)[
                "status"
            ]
            == "STALE"
        )
        persist_alerts(store, [])
        assert store.connection.execute("SELECT status FROM operational_alerts").fetchone()[0] == "RESOLVED"


def test_resource_metrics_include_lifetime_and_wal(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path)
    config.ensure_directories()
    with ObservatoryStore(config.database_path) as store:
        metrics = resource_metrics(config, store=store)
        assert metrics["process_lifetime_seconds"] >= 0
        assert metrics["wal_bytes"] >= 0
        assert metrics["database_bytes"] > 0


def test_consistent_backup_restores_cursor_and_research_state(tmp_path: Path) -> None:
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "restore" / "restored.sqlite3"
    with ObservatoryStore(source) as store:
        assert store.insert_observation(observation())
        store.set_cursor("TEST_REPEAT", "DEFAULT", "cursor-1", T0)
        store.backup(backup)
    ObservatoryStore.restore(backup=backup, destination=restored)
    with ObservatoryStore.open_read_only(restored) as store:
        assert store.integrity_check() == "ok"
        assert len(store.observations()) == 1
        assert store.get_cursor("TEST_REPEAT") == "cursor-1"


def test_stale_lease_is_archived_without_manual_deletion(tmp_path: Path) -> None:
    current = [T0]
    first = ProcessLease(tmp_path / "collector.lease.json", stale_seconds=2, clock=lambda: current[0])
    first.acquire()
    current[0] += timedelta(seconds=3)
    recovered = ProcessLease(tmp_path / "collector.lease.json", stale_seconds=2, clock=lambda: current[0])
    recovered.acquire()
    assert list(tmp_path.glob("collector.lease.json.stale.*"))
    recovered.release()


def test_windows_xml_is_least_privilege_bounded_and_secret_free(tmp_path: Path) -> None:
    xml = windows_task_xml(
        executable=(tmp_path / "bin" / "ragnatela.exe"),
        state_root=(tmp_path / "state"),
        principal_id="S-1-5-21-1000",
    )
    assert "<RunLevel>LeastPrivilege</RunLevel>" in xml
    assert "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>" in xml
    assert "<Count>3</Count>" in xml
    assert "<AllowHardTerminate>false</AllowHardTerminate>" in xml
    assert "token" not in xml.lower()
    assert "password>" not in xml.lower()
    with pytest.raises(ValueError, match="dedicated"):
        windows_task_xml(
            executable=tmp_path / "ragnatela.exe",
            state_root=tmp_path,
            principal_id="S-1-5-19",
        )


def test_endurance_source_contains_no_broker_mutation_or_startup_install() -> None:
    source = (Path(__file__).parents[1] / "src" / "ragnatela" / "endurance.py").read_text(encoding="utf-8")
    forbidden = ("submit_order(", "modify_position(", "schtasks", "Register-ScheduledTask", "sc.exe create")
    assert not any(term in source for term in forbidden)
