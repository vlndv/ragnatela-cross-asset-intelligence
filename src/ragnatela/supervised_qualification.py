"""Fixed-window R5.1 supervisor for the existing collector and read-only clients."""

from __future__ import annotations

import csv
import http.client
import json
import os
import secrets
import statistics
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.endurance import BOUNDED_AUTHORIZATION, EndurancePlan, FaultInjectingProvider
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.live_processing import LiveRelationshipProcessor
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import iso
from ragnatela.observatory_service import (
    ActiveLeaseError,
    CollectorService,
    ProcessLease,
    request_graceful_stop,
)
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.operational_monitoring import (
    classify_operational_health,
    evaluate_operational_health,
    persist_alerts,
)
from ragnatela.provider_registry import configured_providers
from ragnatela.scoped_resources import reserve_evidence_root, retain_resource_guards
from ragnatela.terminal_dashboard import SCREENS, DashboardReader

EXPECTED_PROVIDERS = (
    "OANDA_PRACTICE_CANDLES",
    "FEDERAL_RESERVE_BOARD_H10",
    "FEDERAL_RESERVE_BOARD_H15",
)
API_PATHS = (
    "/v1/health",
    "/v1/intelligence/latest",
    "/v1/market-memory/observations?limit=20",
    "/v1/relationships",
    "/v1/graph/snapshot",
    "/v1/events",
    "/v1/research/evidence?q=RAGNATELA",
    "/v1/sources",
    "/v1/assets",
)


@dataclass(frozen=True, slots=True)
class SupervisedSchedule:
    duration_seconds: float = 14_400
    poll_seconds: float = 60
    sample_seconds: float = 30
    checkpoint_seconds: float = 300
    network_failure_at: float = 3_600
    process_crash_at: float = 7_200
    backup_at: float = 10_800

    def validate(self) -> None:
        if self.duration_seconds != 14_400:
            raise ValueError("R5.1 qualification requires exactly 14,400 seconds")
        points = (self.network_failure_at, self.process_crash_at, self.backup_at)
        if not 0 < points[0] < points[1] < points[2] < self.duration_seconds:
            raise ValueError("recovery schedule must be ordered inside the fixed window")
        if min(self.poll_seconds, self.sample_seconds, self.checkpoint_seconds) <= 0:
            raise ValueError("sampling intervals must be positive")


def _atomic_json(path: Path, payload: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(canonical_json_bytes(payload) + b"\n")
    temporary.replace(path)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = sorted({field for row in rows for field in row}) or ["status"]
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _counts(store: ObservatoryStore) -> dict[str, int]:
    tables = (
        "observations",
        "relationships",
        "graph_edges",
        "prospective_events",
        "prospective_outcomes",
        "provider_requests",
        "collection_runs",
        "data_gaps",
    )
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in tables
    }


def _cursor_manifest(store: ObservatoryStore) -> list[dict[str, str]]:
    return [
        {
            "provider": str(row["provider"]),
            "stream": str(row["stream"]),
            "cursor_sha256": sha256(str(row["cursor"]).encode()).hexdigest(),
            "updated_at": str(row["updated_at"]),
        }
        for row in store.connection.execute(
            "SELECT provider,stream,cursor,updated_at FROM provider_cursors ORDER BY provider,stream"
        )
    ]


def _cursor_state(store: ObservatoryStore) -> dict[tuple[str, str], tuple[str, str]]:
    return {
        (str(row["provider"]), str(row["stream"])): (str(row["cursor"]), str(row["updated_at"]))
        for row in store.connection.execute(
            "SELECT provider,stream,cursor,updated_at FROM provider_cursors ORDER BY provider,stream"
        )
    }


def _cursor_position(provider: str, cursor: str) -> str | None:
    try:
        payload = json.loads(cursor)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if provider == "OANDA_PRACTICE_CANDLES":
        latest = payload.get("latest", {})
        timestamps = [timestamp for values in latest.values() for timestamp in values]
        return max(timestamps, default=None)
    values = payload.get("values", {})
    dates = [key.rsplit(":", 1)[-1] for key in values]
    return max(dates, default=None)


def _cursor_continuity(
    before: dict[tuple[str, str], tuple[str, str]],
    after: dict[tuple[str, str], tuple[str, str]],
) -> bool:
    if not set(before).issubset(after):
        return False
    for key, (before_cursor, before_updated) in before.items():
        after_cursor, after_updated = after[key]
        if after_updated < before_updated:
            return False
        if before_cursor == after_cursor:
            continue
        before_position = _cursor_position(key[0], before_cursor)
        after_position = _cursor_position(key[0], after_cursor)
        if before_position is None or after_position is None or after_position < before_position:
            return False
    return True


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, int(len(ordered) * fraction + 0.999999) - 1))]


def _summary(values: list[float]) -> dict[str, float | None]:
    return {
        "median": statistics.median(values) if values else None,
        "p95": _percentile(values, 0.95),
        "maximum": max(values) if values else None,
    }


def _start_process(
    arguments: list[str], *, environment: dict[str, str], log: Path
) -> subprocess.Popen[bytes]:
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with log.open("ab") as handle:
        return subprocess.Popen(
            arguments,
            cwd=Path(__file__).resolve().parents[2],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=handle,
            creationflags=creationflags,
        )


def _child_environment() -> dict[str, str]:
    environment = os.environ.copy()
    source = str(Path(__file__).resolve().parents[1])
    environment["PYTHONPATH"] = source + os.pathsep + environment.get("PYTHONPATH", "")
    return environment


def _start_collector(config: ObservatoryConfig, evidence_root: Path) -> subprocess.Popen[bytes]:
    interpreter = str(getattr(sys, "_base_executable", sys.executable))
    return _start_process(
        [interpreter, "-m", "ragnatela", "observatory-run", "--state-root", str(config.state_root)],
        environment=_child_environment(),
        log=evidence_root / "collector-private.log",
    )


def _start_api(
    config: ObservatoryConfig, evidence_root: Path, token: str, port: int
) -> subprocess.Popen[bytes]:
    interpreter = str(getattr(sys, "_base_executable", sys.executable))
    environment = _child_environment()
    environment["RAGNATELA_API_TOKEN"] = token
    environment["RAGNATELA_HOST"] = "127.0.0.1"
    environment["RAGNATELA_PORT"] = str(port)
    return _start_process(
        [
            interpreter,
            "-m",
            "ragnatela",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--database",
            str(config.database_path),
        ],
        environment=environment,
        log=evidence_root / "api-private.log",
    )


def _wait_running(config: ObservatoryConfig, process: subprocess.Popen[bytes], timeout: float = 45) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("collector exited before RUNNING heartbeat")
        if config.database_path.is_file() and config.lease_path.is_file():
            with ObservatoryStore.open_read_only(config.database_path) as store:
                status = store.service_status()
            lease = json.loads(config.lease_path.read_text(encoding="utf-8"))
            if (
                status.get("state") == "RUNNING"
                and int(status.get("process_id", -1)) == process.pid
                and int(lease.get("pid", -1)) == process.pid
            ):
                return
        time.sleep(0.25)
    raise TimeoutError("collector did not reach verified RUNNING state")


def _graceful_stop(config: ObservatoryConfig, process: subprocess.Popen[bytes], timeout: float = 90) -> None:
    if process.poll() is not None:
        return
    request_graceful_stop(config)
    process.wait(timeout=timeout)
    if config.lease_path.exists():
        raise RuntimeError("graceful stop did not release the collector lease")


def _api_request(port: int, token: str, path: str, *, method: str = "GET") -> tuple[int, float]:
    started = time.perf_counter()
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, headers={"Authorization": f"Bearer {token}"})
        response = connection.getresponse()
        response.read()
        return response.status, (time.perf_counter() - started) * 1000
    finally:
        connection.close()


def _api_probe(port: int, token: str) -> list[dict[str, Any]]:
    rows = []
    for path in API_PATHS:
        status, latency = _api_request(port, token, path)
        if status != 200:
            raise RuntimeError(f"scheduled API GET failed for {path}: {status}")
        rows.append({"path": path.split("?")[0], "status": status, "latency_ms": latency})
    post_status, post_latency = _api_request(port, token, "/v1/intelligence/latest", method="POST")
    if post_status != 405:
        raise RuntimeError("read-only API accepted a non-GET request")
    rows.append(
        {
            "path": "/v1/intelligence/latest",
            "method": "POST",
            "status": post_status,
            "latency_ms": post_latency,
        }
    )
    return rows


def _dashboard_probe(database: Path) -> dict[str, Any]:
    reader = DashboardReader(database)
    snapshots = {screen.value: reader.snapshot(screen) for screen in SCREENS}
    assets = snapshots["ASSETS"].get("latest", {})
    return {
        "screens": sorted(snapshots),
        "xauusd_present": "XAUUSD" in assets,
        "xagusd_present": "XAGUSD" in assets,
    }


def _network_recovery(config: ObservatoryConfig) -> dict[str, Any]:
    started = time.monotonic()
    providers = configured_providers()
    oanda = next(provider for provider in providers if provider.provider_id == "OANDA_PRACTICE_CANDLES")
    due_deadline = time.monotonic() + 75
    while True:
        with ObservatoryStore.open_read_only(config.database_path) as store:
            previous = store.latest_successful_run(oanda.provider_id)
        if (
            previous is None
            or (datetime.now(UTC) - previous).total_seconds() >= oanda.minimum_interval_seconds
        ):
            break
        if time.monotonic() >= due_deadline:
            raise TimeoutError("OANDA fault injection could not reach an eligible collection interval")
        time.sleep(0.5)
    injected = FaultInjectingProvider(
        oanda,
        frozenset(range(1, config.reconnect_attempts + 2)),
        exception_factory=lambda: TimeoutError("R5_1_INJECTED_PROVIDER_TIMEOUT"),
    )
    service = CollectorService(config, (injected,), processor=LiveRelationshipProcessor())
    with ObservatoryStore(config.database_path) as store:
        failure = service.run_once(store)
        alerts_during = evaluate_operational_health(
            store, now=datetime.now(UTC), database_path=config.database_path
        )
        persist_alerts(store, alerts_during)
        recovery = service.run_once(store)
        alerts_after = evaluate_operational_health(
            store, now=datetime.now(UTC), database_path=config.database_path
        )
        persist_alerts(store, alerts_after)
        open_gaps = int(
            store.connection.execute(
                "SELECT COUNT(*) FROM data_gaps WHERE provider=? AND ended_at IS NULL",
                (oanda.provider_id,),
            ).fetchone()[0]
        )
        integrity = store.integrity_check()
    failed_status = failure["providers"][oanda.provider_id]["status"]
    recovered_status = recovery["providers"][oanda.provider_id]["status"]
    return {
        "evidence_type": "DELIBERATE_ADAPTER_FAULT_WITH_AUTHENTIC_RECOVERY",
        "failed_status": failed_status,
        "recovered_status": recovered_status,
        "retry_attempts": config.reconnect_attempts + 1,
        "open_gaps_after_recovery": open_gaps,
        "integrity": integrity,
        "duration_seconds": round(time.monotonic() - started, 6),
        "pass": failed_status == "FAILED"
        and recovered_status == "SUCCESS"
        and open_gaps == 0
        and integrity == "ok",
    }


def _crash_recovery(
    config: ObservatoryConfig, process: subprocess.Popen[bytes], evidence_root: Path
) -> tuple[subprocess.Popen[bytes], dict[str, Any]]:
    started = time.monotonic()
    if not config.lease_path.is_file():
        raise RuntimeError("verified crash target has no active lease")
    lease = json.loads(config.lease_path.read_text(encoding="utf-8"))
    if int(lease.get("pid", -1)) != process.pid:
        raise RuntimeError("refusing to terminate a process that does not own the R5.1 lease")
    with ObservatoryStore.open_read_only(config.database_path) as store:
        before_counts = _counts(store)
        before_cursors = _cursor_manifest(store)
        before_cursor_state = _cursor_state(store)
        before_integrity = store.integrity_check()
    crashed_at = datetime.now(UTC)
    process.kill()
    process.wait(timeout=15)
    active_rejected = False
    try:
        probe = ProcessLease(config.lease_path, stale_seconds=config.lease_stale_seconds)
        probe.acquire()
        probe.release()
    except ActiveLeaseError:
        active_rejected = True
    heartbeat = datetime.fromisoformat(str(lease["heartbeat_at"]))
    while (datetime.now(UTC) - heartbeat).total_seconds() <= config.lease_stale_seconds + 1:
        time.sleep(0.5)
    stale_checked_at = datetime.now(UTC)
    with ObservatoryStore.open_read_only(config.database_path) as store:
        stale_health = classify_operational_health(
            store, now=stale_checked_at, heartbeat_stale_seconds=config.lease_stale_seconds
        )["status"]
    recovered = _start_collector(config, evidence_root)
    _wait_running(config, recovered)
    with ObservatoryStore.open_read_only(config.database_path) as store:
        after_counts = _counts(store)
        after_cursors = _cursor_manifest(store)
        after_cursor_state = _cursor_state(store)
        after_integrity = store.integrity_check()
    stale_archived = bool(list(config.state_root.glob("collector.lease.json.stale.*")))
    counts_non_decreasing = all(after_counts[name] >= count for name, count in before_counts.items())
    cursor_continuity = _cursor_continuity(before_cursor_state, after_cursor_state)
    return recovered, {
        "evidence_type": "FORCED_TERMINATION_OF_VERIFIED_R5_1_COLLECTOR",
        "crashed_at": iso(crashed_at),
        "terminated_process_id": process.pid,
        "recovered_process_id": recovered.pid,
        "active_lease_rejected": active_rejected,
        "stale_lease_archived": stale_archived,
        "before_counts": before_counts,
        "after_counts": after_counts,
        "counts_non_decreasing": counts_non_decreasing,
        "before_cursor_manifest": before_cursors,
        "after_cursor_manifest": after_cursors,
        "cursor_continuity": cursor_continuity,
        "integrity_before": before_integrity,
        "integrity_after": after_integrity,
        "stale_checked_at": iso(stale_checked_at),
        "stale_health_status": stale_health,
        "duration_seconds": round(time.monotonic() - started, 6),
        "pass": active_rejected
        and stale_archived
        and counts_non_decreasing
        and cursor_continuity
        and before_integrity == after_integrity == "ok",
    }


def _backup_restore(config: ObservatoryConfig, evidence_root: Path, label: str) -> dict[str, Any]:
    backup = evidence_root / f"{label}-backup.sqlite3"
    restore = evidence_root / f"{label}-restore" / "ragnatela.sqlite3"
    if backup.exists() or restore.exists():
        raise FileExistsError("backup validation destinations must be unused")
    with ObservatoryStore.open_read_only(config.database_path) as store:
        store.backup(backup)
    ObservatoryStore.restore(backup=backup, destination=restore)
    checkpoint = datetime.now(UTC)
    comparisons = []
    for path in (backup, restore):
        with ObservatoryStore.open_read_only(path) as store:
            comparisons.append(
                {
                    "integrity": store.integrity_check(),
                    "counts": _counts(store),
                    "cursors": _cursor_manifest(store),
                    "snapshot": build_intelligence_snapshot(
                        store, valid_as_of=checkpoint, known_at=checkpoint, generated_at=checkpoint
                    )["deterministic_fingerprint"],
                }
            )
    return {
        "label": label,
        "backup_sha256": sha256(backup.read_bytes()).hexdigest(),
        "backup_bytes": backup.stat().st_size,
        "integrity": comparisons[0]["integrity"],
        "counts_equal": comparisons[0]["counts"] == comparisons[1]["counts"],
        "cursors_equal": comparisons[0]["cursors"] == comparisons[1]["cursors"],
        "snapshot_equal": comparisons[0]["snapshot"] == comparisons[1]["snapshot"],
        "pass": comparisons[0] == comparisons[1] and comparisons[0]["integrity"] == "ok",
    }


def qualification_pass(summary: dict[str, Any]) -> bool:
    return bool(
        summary.get("actual_elapsed_seconds", 0) >= 14_400
        and summary.get("configured_provider_ids") == list(EXPECTED_PROVIDERS)
        and summary.get("sqlite_integrity") == "ok"
        and summary.get("network_recovery", {}).get("pass")
        and summary.get("process_recovery", {}).get("pass")
        and summary.get("backup_restore", {}).get("pass")
        and summary.get("api_failures") == 0
        and summary.get("dashboard_failures") == 0
        and summary.get("unexpected_provider_failures") == 0
        and summary.get("estimated_expenditure_usd") == "0"
        and summary.get("source_request_coverage_pass") is True
        and summary.get("metal_observation_coverage_pass") is True
    )


@retain_resource_guards
def run_supervised_qualification(
    *,
    run_id: str,
    config: ObservatoryConfig,
    evidence_root: Path,
    schedule: SupervisedSchedule,
    api_port: int,
    resource_scope: ExitStack,
) -> dict[str, Any]:
    schedule.validate()
    resource_scope.enter_context(reserve_evidence_root(evidence_root))
    if evidence_root.exists() and any(evidence_root.iterdir()):
        raise FileExistsError("private evidence root must be empty")
    evidence_root.mkdir(parents=True, exist_ok=True)
    if not config.database_path.is_file():
        raise FileNotFoundError("isolated candidate database must exist before qualification")
    providers = configured_providers()
    provider_ids = tuple(provider.provider_id for provider in providers)
    if provider_ids != EXPECTED_PROVIDERS:
        raise ValueError(f"five-source provider registry is incomplete: {provider_ids}")
    plan = EndurancePlan(
        run_id=run_id,
        duration_seconds=schedule.duration_seconds,
        poll_seconds=schedule.poll_seconds,
        sample_seconds=schedule.sample_seconds,
        checkpoint_seconds=schedule.checkpoint_seconds,
        authorization=BOUNDED_AUTHORIZATION,
    )
    fingerprint = plan.fingerprint(config, provider_ids)
    with ObservatoryStore.open_read_only(config.database_path) as store:
        initial_counts = _counts(store)
        initial_integrity = store.integrity_check()
    if initial_integrity != "ok" or config.lease_path.exists() or config.stop_path.exists():
        raise RuntimeError("candidate state did not satisfy the clean start gate")
    started_utc = datetime.now(UTC)
    started_monotonic = time.monotonic()
    timeline: list[dict[str, Any]] = [{"state": "RUNNING", "at": iso(started_utc)}]
    resources: list[dict[str, Any]] = []
    health_rows: list[dict[str, Any]] = []
    api_rows: list[dict[str, Any]] = []
    dashboard_rows: list[dict[str, Any]] = []
    network_result: dict[str, Any] = {}
    crash_result: dict[str, Any] = {}
    backup_result: dict[str, Any] = {}
    collector: subprocess.Popen[bytes] | None = None
    api: subprocess.Popen[bytes] | None = None
    api_token = secrets.token_urlsafe(32)
    next_sample = 0.0
    next_checkpoint = 0.0
    next_reader = 0.0
    network_done = crash_done = backup_done = False
    administrative_stop = False
    owner_stop = evidence_root / "OWNER_STOP"

    def checkpoint(status: str) -> None:
        _atomic_json(
            evidence_root / "R5_1_SUPERVISOR_LEDGER.json",
            {
                "schema": "RAGNATELA_R5_1_SUPERVISED_LEDGER_V1",
                "run_id": run_id,
                "config_fingerprint": fingerprint,
                "planned_duration_seconds": schedule.duration_seconds,
                "started_at": iso(started_utc),
                "status": status,
                "timeline": timeline,
                "network_recovery": network_result,
                "process_recovery": crash_result,
                "backup_restore": backup_result,
            },
        )
        _write_csv(evidence_root / "R5_1_RESOURCE_PROFILE.csv", resources)
        _write_csv(evidence_root / "R5_1_HEALTH_TIMELINE.csv", health_rows)
        _write_csv(evidence_root / "R5_1_API_PROFILE.csv", api_rows)
        _write_csv(evidence_root / "R5_1_TERMINAL_PROFILE.csv", dashboard_rows)

    try:
        collector = _start_collector(config, evidence_root)
        _wait_running(config, collector)
        api = _start_api(config, evidence_root, api_token, api_port)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if api.poll() is not None:
                raise RuntimeError("loopback API exited during startup")
            try:
                if _api_request(api_port, api_token, "/v1/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("loopback API did not become ready")
        while True:
            elapsed = max(0.0, time.monotonic() - started_monotonic)
            if elapsed >= schedule.duration_seconds:
                break
            if owner_stop.exists():
                administrative_stop = True
                break
            if api.poll() is not None:
                raise RuntimeError("loopback API exited unexpectedly")
            if collector.poll() is not None:
                raise RuntimeError("collector exited outside the scheduled recovery event")
            if not network_done and elapsed >= schedule.network_failure_at:
                timeline.append({"state": "NETWORK_FAULT_BEGIN", "at": iso(datetime.now(UTC))})
                _graceful_stop(config, collector)
                network_result = _network_recovery(config)
                if not network_result["pass"]:
                    raise RuntimeError("scheduled network recovery did not pass")
                collector = _start_collector(config, evidence_root)
                _wait_running(config, collector)
                network_done = True
                timeline.append({"state": "NETWORK_RECOVERED", "at": iso(datetime.now(UTC))})
            elapsed = max(0.0, time.monotonic() - started_monotonic)
            if not crash_done and elapsed >= schedule.process_crash_at:
                timeline.append({"state": "PROCESS_CRASH_BEGIN", "at": iso(datetime.now(UTC))})
                collector, crash_result = _crash_recovery(config, collector, evidence_root)
                if not crash_result["pass"]:
                    raise RuntimeError("scheduled process recovery did not pass")
                crash_done = True
                health_rows.append(
                    {
                        "sampled_at": crash_result["stale_checked_at"],
                        "elapsed_seconds": round(elapsed, 6),
                        "status": crash_result["stale_health_status"],
                        "heartbeat_state": "CRASHED_STALE_LEASE",
                        "sqlite_integrity": crash_result["integrity_after"],
                    }
                )
                timeline.append({"state": "PROCESS_RECOVERED", "at": iso(datetime.now(UTC))})
            elapsed = max(0.0, time.monotonic() - started_monotonic)
            if not backup_done and elapsed >= schedule.backup_at:
                backup_result = _backup_restore(config, evidence_root, "minute-180")
                if not backup_result["pass"]:
                    raise RuntimeError("scheduled backup/restore did not pass")
                backup_done = True
                timeline.append({"state": "BACKUP_RESTORE_VERIFIED", "at": iso(datetime.now(UTC))})
            if elapsed >= next_sample:
                sampled = datetime.now(UTC)
                with ObservatoryStore.open_read_only(config.database_path) as store:
                    status = store.service_status()
                    health = classify_operational_health(
                        store,
                        now=sampled,
                        heartbeat_stale_seconds=max(120, int(schedule.poll_seconds * 2)),
                    )
                    integrity = store.integrity_check()
                metrics = status.get("metrics", {})
                resources.append(
                    {
                        "sampled_at": iso(sampled),
                        "elapsed_seconds": round(elapsed, 6),
                        "collector_process_id": status.get("process_id"),
                        "process_memory_bytes": metrics.get("process_memory_bytes"),
                        "process_cpu_seconds": metrics.get("process_cpu_seconds"),
                        "process_lifetime_seconds": metrics.get("process_lifetime_seconds"),
                        "database_bytes": metrics.get("database_bytes"),
                        "wal_bytes": metrics.get("wal_bytes"),
                        "disk_free_bytes": metrics.get("disk_free_bytes"),
                        "queue_backlog": metrics.get("queue_backlog"),
                    }
                )
                health_rows.append(
                    {
                        "sampled_at": iso(sampled),
                        "elapsed_seconds": round(elapsed, 6),
                        "status": health["status"],
                        "heartbeat_state": status.get("state"),
                        "sqlite_integrity": integrity,
                    }
                )
                next_sample += schedule.sample_seconds
            if elapsed >= next_reader:
                sampled = iso(datetime.now(UTC))
                for row in _api_probe(api_port, api_token):
                    api_rows.append({"sampled_at": sampled, **row})
                dashboard = _dashboard_probe(config.database_path)
                dashboard_rows.append(
                    {
                        "sampled_at": sampled,
                        "screen_count": len(dashboard["screens"]),
                        "xauusd_present": dashboard["xauusd_present"],
                        "xagusd_present": dashboard["xagusd_present"],
                    }
                )
                next_reader += schedule.checkpoint_seconds
            if elapsed >= next_checkpoint:
                checkpoint("RUNNING")
                next_checkpoint += schedule.checkpoint_seconds
            time.sleep(0.25)
        timeline.append({"state": "STOP_REQUESTED", "at": iso(datetime.now(UTC))})
        _graceful_stop(config, collector)
        timeline.append({"state": "FINAL_CHECKPOINT", "at": iso(datetime.now(UTC))})
        final_backup = _backup_restore(config, evidence_root, "final")
        if not final_backup["pass"]:
            raise RuntimeError("final backup/restore did not pass")
        timeline.append({"state": "STOPPED", "at": iso(datetime.now(UTC))})
        finished_utc = datetime.now(UTC)
        actual_elapsed = max(0.0, time.monotonic() - started_monotonic)
        with ObservatoryStore.open_read_only(config.database_path) as store:
            final_counts = _counts(store)
            final_integrity = store.integrity_check()
            deliberate_failures = int(
                store.connection.execute(
                    "SELECT COUNT(*) FROM collection_runs WHERE started_at>=? AND status='FAILED' "
                    "AND details_json LIKE '%TIMEOUTERROR%'",
                    (iso(started_utc),),
                ).fetchone()[0]
            )
            all_failures = int(
                store.connection.execute(
                    "SELECT COALESCE(SUM(failure_count),0) FROM collection_runs WHERE started_at>=?",
                    (iso(started_utc),),
                ).fetchone()[0]
            )
            duplicates = int(
                store.connection.execute(
                    "SELECT COALESCE(SUM(duplicate_count),0) FROM collection_runs WHERE started_at>=?",
                    (iso(started_utc),),
                ).fetchone()[0]
            )
            expenditure = sum(
                float(row[0])
                for row in store.connection.execute(
                    "SELECT estimated_expenditure_usd FROM provider_requests WHERE started_at>=?",
                    (iso(started_utc),),
                )
            )
            request_summary = [
                dict(row)
                for row in store.connection.execute(
                    """SELECT provider,COUNT(*) AS requests,
                SUM(CASE WHEN outcome='SUCCESS' THEN 1 ELSE 0 END) AS successful,
                COALESCE(SUM(record_count),0) AS authentic_records,
                COALESCE(SUM(bytes_received),0) AS bytes_received
                FROM provider_requests WHERE started_at>=? GROUP BY provider ORDER BY provider""",
                    (iso(started_utc),),
                )
            ]
            cycle_count = int(
                store.connection.execute(
                    "SELECT COUNT(*) FROM collection_runs WHERE started_at>=?", (iso(started_utc),)
                ).fetchone()[0]
            )
            persisted_by_instrument = {
                str(row["instrument"]): int(row["records"])
                for row in store.connection.execute(
                    """SELECT instrument,COUNT(*) AS records FROM observations
                    WHERE receipt_timestamp>=? GROUP BY instrument""",
                    (iso(started_utc),),
                )
            }
            gap_count = int(
                store.connection.execute(
                    "SELECT COUNT(*) FROM data_gaps WHERE recorded_at>=?", (iso(started_utc),)
                ).fetchone()[0]
            )
            source_rows = [
                dict(row)
                for row in store.connection.execute(
                    """SELECT source,instrument,timeframe,COUNT(*) AS accepted_records,
                MIN(source_timestamp) AS first_source_timestamp,
                MAX(source_timestamp) AS last_source_timestamp
                FROM observations WHERE receipt_timestamp>=?
                GROUP BY source,instrument,timeframe ORDER BY source,instrument,timeframe""",
                    (iso(started_utc),),
                )
            ]
        _write_csv(evidence_root / "R5_1_SOURCE_COVERAGE.csv", source_rows)
        api_latencies = [float(row["latency_ms"]) for row in api_rows]
        memory = [
            float(row["process_memory_bytes"])
            for row in resources
            if row.get("process_memory_bytes") is not None
        ]
        cpu = [
            float(row["process_cpu_seconds"])
            for row in resources
            if row.get("process_cpu_seconds") is not None
        ]
        database = [
            float(row["database_bytes"]) for row in resources if row.get("database_bytes") is not None
        ]
        wal = [float(row["wal_bytes"]) for row in resources if row.get("wal_bytes") is not None]
        queue = [float(row["queue_backlog"]) for row in resources if row.get("queue_backlog") is not None]
        summary = {
            "run_id": run_id,
            "config_fingerprint": fingerprint,
            "started_at": iso(started_utc),
            "finished_at": iso(finished_utc),
            "planned_duration_seconds": schedule.duration_seconds,
            "actual_elapsed_seconds": round(actual_elapsed, 6),
            "administrative_stop": administrative_stop,
            "configured_provider_ids": list(provider_ids),
            "initial_counts": initial_counts,
            "final_counts": final_counts,
            "collection_cycles": cycle_count,
            "provider_request_summary": request_summary,
            "provider_requests": sum(int(row["requests"]) for row in request_summary),
            "authentic_observations_received": sum(int(row["authentic_records"]) for row in request_summary),
            "new_observations_persisted": final_counts["observations"] - initial_counts["observations"],
            "persisted_by_instrument": persisted_by_instrument,
            "duplicate_records_rejected": duplicates,
            "gap_records": gap_count,
            "deliberate_provider_failures": deliberate_failures,
            "unexpected_provider_failures": max(0, all_failures - deliberate_failures),
            "estimated_expenditure_usd": format(expenditure, ".0f") if expenditure == 0 else str(expenditure),
            "source_request_coverage_pass": {
                row["provider"] for row in request_summary if int(row["successful"] or 0) > 0
            }
            == set(EXPECTED_PROVIDERS),
            "metal_observation_coverage_pass": all(
                persisted_by_instrument.get(instrument, 0) > 0 for instrument in ("XAUUSD", "XAGUSD")
            ),
            "collector_uptime_seconds": round(
                max(
                    0.0,
                    actual_elapsed
                    - float(network_result.get("duration_seconds", 0))
                    - float(crash_result.get("duration_seconds", 0)),
                ),
                6,
            ),
            "sqlite_integrity": final_integrity,
            "network_recovery": network_result,
            "process_recovery": crash_result,
            "backup_restore": {
                "scheduled": backup_result,
                "final": final_backup,
                "pass": backup_result.get("pass") and final_backup.get("pass"),
            },
            "api_requests": len(api_rows),
            "api_failures": sum(1 for row in api_rows if int(row["status"]) not in {200, 405}),
            "api_latency_ms": _summary(api_latencies),
            "dashboard_samples": len(dashboard_rows),
            "dashboard_failures": sum(1 for row in dashboard_rows if int(row["screen_count"]) != 8),
            "resource_summary": {
                "process_memory_bytes": _summary(memory),
                "process_cpu_seconds": _summary(cpu),
                "database_bytes": _summary(database),
                "wal_bytes": _summary(wal),
                "queue_backlog": _summary(queue),
            },
        }
        summary["classification"] = (
            "FOUR_HOUR_SUPERVISED_ENDURANCE_PASS"
            if qualification_pass(summary)
            else "FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL"
        )
        _atomic_json(evidence_root / "R5_1_FINAL_SUMMARY.json", summary)
        checkpoint(summary["classification"])
        return summary
    finally:
        if collector is not None and collector.poll() is None:
            try:
                _graceful_stop(config, collector, timeout=30)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                collector.kill()
                collector.wait(timeout=10)
        if api is not None and api.poll() is None:
            api.terminate()
            try:
                api.wait(timeout=10)
            except subprocess.TimeoutExpired:
                api.kill()
                api.wait(timeout=10)
        api_token = ""


__all__ = [
    "EXPECTED_PROVIDERS",
    "SupervisedSchedule",
    "qualification_pass",
    "run_supervised_qualification",
]
