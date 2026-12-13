from __future__ import annotations

import http.client
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ragnatela.live_providers import ReadOnlyHttpsTransport, ReadOnlyTransportError
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_providers import ProviderBatch
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.operational_monitoring import evaluate_operational_health
from ragnatela.r6_endurance import (
    R6_AUTHORIZATION_SCHEMA,
    R6_FULL_DURATION_SECONDS,
    R6_PROTOCOL_VERSION,
    R6_SMOKE_AUTHORIZATION,
    R6_SOURCE_CONFIGURATION,
    R6EndurancePlan,
    run_r6_qualification,
    state_root_identity,
    validate_owner_authorization,
)
from ragnatela.service_spec import windows_r6_qualification_task_xml, windows_task_xml

CANDIDATE = "1" * 40
PROVIDERS = (
    "OANDA_PRACTICE_CANDLES",
    "FEDERAL_RESERVE_BOARD_H10",
    "FEDERAL_RESERVE_BOARD_H15",
)


def plan(**changes: object) -> R6EndurancePlan:
    values: dict[str, object] = {
        "run_id": "R6-TEST",
        "mode": "SMOKE",
        "duration_seconds": 0.2,
        "poll_seconds": 0.05,
        "sample_seconds": 0.05,
        "checkpoint_seconds": 0.05,
        "reader_probe_seconds": 0.05,
        "backup_seconds": 0.1,
        "candidate_commit": CANDIDATE,
        "authorization": R6_SMOKE_AUTHORIZATION,
    }
    values.update(changes)
    return R6EndurancePlan(**values)  # type: ignore[arg-type]


def test_r6_duration_and_owner_authorization_are_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="receipt"):
        plan(mode="24H", duration_seconds=R6_FULL_DURATION_SECONDS, authorization=None)
    with pytest.raises(ValueError, match="86,400"):
        plan(
            mode="24H",
            duration_seconds=23 * 3600,
            authorization=None,
            authorization_receipt=tmp_path / "receipt.json",
        )
    with pytest.raises(ValueError, match="300"):
        plan(duration_seconds=301)


def test_r6_receipt_binds_run_commit_sources_state_and_zero_cost(tmp_path: Path) -> None:
    config = ObservatoryConfig(state_root=tmp_path / "state")
    evidence_root = tmp_path / "private-evidence"
    receipt = tmp_path / "receipt.json"
    document = {
        "schema": R6_AUTHORIZATION_SCHEMA,
        "decision": "AUTHORIZED",
        "protocol_version": R6_PROTOCOL_VERSION,
        "approved_run_id": "R6-LIVE-001",
        "candidate_commit": CANDIDATE,
        "source_configuration": list(R6_SOURCE_CONFIGURATION),
        "provider_ids": list(PROVIDERS),
        "state_root_identity": state_root_identity(config.state_root),
        "private_evidence_root_identity": state_root_identity(evidence_root),
        "maximum_duration_seconds": 86_400,
        "credential_source": "WINDOWS_CREDENTIAL_MANAGER",
        "supervision_and_stop": "CHECKPOINTED_LOOPBACK_SUPERVISION_AND_STOP_FILE",
        "permitted_recovery_behavior": "BOUNDED_RETRY_CIRCUIT_BREAKER_AND_THREE_TASK_RESTARTS",
        "data_collection_scope": "READ_ONLY_FIVE_SOURCE_RESEARCH",
        "expenditure_ceiling_usd": "0",
        "execution_environment": "WINDOWS",
        "trading_execution_authorization": "NONE",
        "ownership_safety": "SQLITE_GENERATION_FENCING_AND_BOUNDED_HEARTBEAT_V2",
        "approved_at": "2026-12-05T12:00:00+00:00",
    }
    receipt.write_text(json.dumps(document), encoding="utf-8")
    live_plan = plan(
        run_id="R6-LIVE-001",
        mode="24H",
        duration_seconds=86_400,
        authorization=None,
        authorization_receipt=receipt,
    )
    digest = validate_owner_authorization(
        plan=live_plan,
        config=config,
        provider_ids=PROVIDERS,
        evidence_root=evidence_root,
        environment={"RAGNATELA_OANDA_CREDENTIAL_SOURCE": "WINDOWS_CREDENTIAL_MANAGER"},
    )
    assert digest and len(digest) == 64
    document["expenditure_ceiling_usd"] = "1"
    receipt.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(PermissionError, match="expenditure_ceiling_usd"):
        validate_owner_authorization(
            plan=live_plan,
            config=config,
            provider_ids=PROVIDERS,
            evidence_root=evidence_root,
            environment={"RAGNATELA_OANDA_CREDENTIAL_SOURCE": "WINDOWS_CREDENTIAL_MANAGER"},
        )


@dataclass
class EmptyProvider:
    provider_id: str
    minimum_interval_seconds: float = 0.01

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        current = int(cursor or "0") + 1
        return ProviderBatch(self.provider_id, (), str(current), "AVAILABLE")


def test_r6_smoke_runs_bounded_authenticated_readers_and_backup(tmp_path: Path) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path / "state",
        poll_seconds=0.05,
        heartbeat_seconds=0.01,
        lease_stale_seconds=1,
    )
    duration = 1.0
    result = run_r6_qualification(
        plan=plan(duration_seconds=duration),
        config=config,
        providers=tuple(EmptyProvider(provider) for provider in PROVIDERS),
        evidence_root=tmp_path / "evidence",
    )
    assert result["classification"] == "R6_ENGINEERING_SMOKE_PASS"
    assert result["actual_elapsed_seconds"] == pytest.approx(duration, abs=0.05)
    assert result["gates"]["api_authenticated_read_only"] is True
    assert result["gates"]["terminal_independence"] is True
    assert result["gates"]["backup_restore"] is True
    assert not config.lease_path.exists()
    ledger = json.loads((tmp_path / "evidence" / "R6_24H_EXECUTION_LEDGER.json").read_text())
    assert ledger["authorization_receipt_sha256"] is None
    assert "token" not in json.dumps(ledger).lower()


def test_r6_emergency_stop_is_early_bounded_and_releases_lease(tmp_path: Path) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path / "state",
        poll_seconds=0.05,
        heartbeat_seconds=0.01,
        lease_stale_seconds=1,
    )
    calls = 0

    def stop_after_first_wait(_seconds: float) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            config.stop_path.write_text("owner stop", encoding="utf-8")

    result = run_r6_qualification(
        plan=plan(duration_seconds=1),
        config=config,
        providers=tuple(EmptyProvider(provider) for provider in PROVIDERS),
        evidence_root=tmp_path / "evidence",
        sleeper=stop_after_first_wait,
    )
    assert result["classification"] == "R6_ENGINEERING_SMOKE_PARTIAL"
    assert result["actual_elapsed_seconds"] < 1
    assert result["gates"]["no_administrative_stop"] is False
    assert not config.lease_path.exists()


def test_windows_task_specs_are_demand_start_least_privilege_and_secret_free(tmp_path: Path) -> None:
    executable = (tmp_path / "venv" / "Scripts" / "ragnatela.exe").resolve()
    state = (tmp_path / "state").resolve()
    xml = windows_task_xml(
        executable=executable,
        state_root=state,
        principal_id="S-1-5-21-1000",
        working_directory=tmp_path.resolve(),
    )
    assert "<Triggers />" in xml and "BootTrigger" not in xml
    assert "<ExecutionTimeLimit>PT25H</ExecutionTimeLimit>" in xml
    assert str(tmp_path.resolve()) in xml
    r6_xml = windows_r6_qualification_task_xml(
        executable=executable,
        state_root=state,
        evidence_root=(tmp_path / "evidence").resolve(),
        authorization_receipt=(tmp_path / "private" / "authorization.json").resolve(),
        principal_id="S-1-5-21-1000",
        run_id="R6-LIVE-001",
        candidate_commit=CANDIDATE,
        api_port=8765,
        working_directory=tmp_path.resolve(),
    )
    assert "<Enabled>false</Enabled>" in r6_xml
    assert "--mode 24h" in r6_xml and "--resume" in r6_xml
    assert "BootTrigger" not in r6_xml and "LocalSystem" not in r6_xml
    assert "RAGNATELA_OANDA_API_TOKEN" not in r6_xml


def test_monitoring_detects_wal_growth_without_modifying_database(tmp_path: Path) -> None:
    database = tmp_path / "ragnatela.sqlite3"
    with ObservatoryStore(database) as store:
        store.heartbeat(
            service_id="RAGNATELA_COLLECTOR",
            process_id=1,
            started_at=datetime.now(UTC),
            heartbeat_at=datetime.now(UTC),
            state="RUNNING",
            metrics={"queue_backlog": 0, "queue_limit": 10},
        )
        wal = database.with_name(database.name + "-wal")
        existing_wal = wal.read_bytes()
        assert len(existing_wal) > 16
        alerts = evaluate_operational_health(
            store,
            now=datetime.now(UTC),
            database_path=database,
            minimum_disk_free_bytes=0,
            maximum_wal_bytes=16,
        )
        assert "EXCESSIVE_WAL_GROWTH" in {row["alert_type"] for row in alerts}
        assert wal.read_bytes() == existing_wal


@pytest.mark.parametrize(("status", "rate_limit"), [(504, "NOT_OBSERVED"), (429, "OBSERVED")])
def test_http_504_and_429_are_detected_and_redacted(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    rate_limit: str,
) -> None:
    class Response:
        def __init__(self) -> None:
            self.status = status

        def read(self, _maximum: int) -> bytes:
            return b"{}"

    class Connection:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def request(self, *_args: object, **_kwargs: object) -> None:
            pass

        def getresponse(self) -> Response:
            return Response()

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    transport = ReadOnlyHttpsTransport(
        provider="R6_TEST",
        allowed_host="example.invalid",
        allowed_paths=frozenset({"/read-only"}),
        authorization="Bearer secret",
    )
    with pytest.raises(ReadOnlyTransportError, match=f"HTTP {status}"):
        transport.get("/read-only", {}, endpoint_class="SIMULATED", retry_count=2)
    ledger = transport.drain_request_ledger()
    assert ledger[0]["status_code"] == status
    assert ledger[0]["rate_limit_state"] == rate_limit
    assert ledger[0]["retry_count"] == 2
    assert "secret" not in json.dumps(ledger)


def test_r6_source_has_no_execution_or_startup_installation_routes() -> None:
    root = Path(__file__).parents[1]
    source = (root / "src" / "ragnatela" / "r6_endurance.py").read_text(encoding="utf-8")
    forbidden = ("submit_order(", "modify_position(", "Register-ScheduledTask", "schtasks", "sc.exe create")
    assert not any(term in source for term in forbidden)
