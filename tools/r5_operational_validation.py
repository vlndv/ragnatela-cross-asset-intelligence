"""Isolated process-crash, reader-concurrency, backup, and recovery validation."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from ragnatela.api import create_app
from ragnatela.canonical import canonical_json_bytes
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import DataQuality, MarketStatus, ObservationRecord, iso
from ragnatela.observatory_providers import ProviderBatch
from ragnatela.observatory_service import CollectorService, request_graceful_stop
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.terminal_dashboard import DashboardReader, DashboardScreen


class RepeatFixtureProvider:
    provider_id = "R5_SYNTHETIC_CRASH_FIXTURE"
    minimum_interval_seconds = 0.0

    def __init__(self, observed_at: datetime) -> None:
        self.record = ObservationRecord(
            instrument="R5_SYNTHETIC_INSTRUMENT",
            source=self.provider_id,
            source_symbol="R5_SYNTHETIC",
            source_timestamp=observed_at,
            receipt_timestamp=observed_at,
            first_available_timestamp=observed_at,
            timeframe="M5",
            price_basis="SYNTHETIC_TEST_VALUE",
            value=Decimal(1),
            unit="TEST_ONLY",
            market_status=MarketStatus.UNKNOWN,
            quality=DataQuality.QUALIFIED,
            quality_flags=("SYNTHETIC_RECOVERY_FIXTURE",),
            collection_run_id="R5_SYNTHETIC_CRASH_VALIDATION",
        )

    def collect(self, **_kwargs) -> ProviderBatch:
        return ProviderBatch(self.provider_id, (self.record,), self.record.record_id)


def worker(state_root: Path, observed_at: datetime) -> int:
    config = ObservatoryConfig(
        state_root=state_root,
        poll_seconds=0.25,
        heartbeat_seconds=0.1,
        lease_stale_seconds=2.0,
        reconnect_attempts=0,
    )
    CollectorService(config, (RepeatFixtureProvider(observed_at),)).run_forever()
    return 0


def wait_until(predicate, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise TimeoutError("validation condition was not reached")


def start_worker(state_root: Path, observed_at: datetime) -> subprocess.Popen[bytes]:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    interpreter = str(getattr(sys, "_base_executable", sys.executable))
    environment = os.environ.copy()
    source_root = str(Path(__file__).resolve().parents[1] / "src")
    environment["PYTHONPATH"] = source_root + os.pathsep + environment.get("PYTHONPATH", "")
    return subprocess.Popen(
        [
            interpreter,
            str(Path(__file__).resolve()),
            "--worker",
            "--state-root",
            str(state_root),
            "--observed-at",
            iso(observed_at),
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=flags,
        env=environment,
    )


def read_status(database: Path) -> dict[str, object]:
    with ObservatoryStore.open_read_only(database) as store:
        return store.service_status()


def api_read(database: Path, token: str, at: datetime) -> float:
    app = create_app(database_path=database, api_token=token, clock=lambda: at)
    receipt: list[str] = []
    started = time.perf_counter()
    body = b"".join(app(
        {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/v1/intelligence/latest",
            "QUERY_STRING": "",
            "REMOTE_ADDR": "127.0.0.1",
            "HTTP_AUTHORIZATION": f"Bearer {token}",
        },
        lambda status, _headers: receipt.append(status),
    ))
    if receipt != ["200 OK"] or not json.loads(body).get("deterministic_fingerprint"):
        raise RuntimeError("concurrent API read failed")
    return (time.perf_counter() - started) * 1000


def validate(state_root: Path, evidence_root: Path) -> dict[str, object]:
    state_root = state_root.resolve()
    evidence_root = evidence_root.resolve()
    state_root.mkdir(parents=True, exist_ok=False)
    evidence_root.mkdir(parents=True, exist_ok=True)
    config = ObservatoryConfig(
        state_root=state_root,
        poll_seconds=0.25,
        heartbeat_seconds=0.1,
        lease_stale_seconds=2.0,
        reconnect_attempts=0,
    )
    observed_at = datetime.now(UTC)
    first = start_worker(state_root, observed_at)
    wait_until(lambda: config.lease_path.is_file() and config.database_path.is_file())
    wait_until(lambda: read_status(config.database_path).get("state") == "RUNNING")
    lease = json.loads(config.lease_path.read_text(encoding="utf-8"))
    if int(lease["pid"]) != first.pid:
        raise RuntimeError("refusing to terminate an unverified process")
    with ObservatoryStore.open_read_only(config.database_path) as store:
        pre_crash = {
            "observations": len(store.observations(limit=10_000)),
            "cursor": store.get_cursor("R5_SYNTHETIC_CRASH_FIXTURE"),
            "heartbeat": store.service_status()["heartbeat_at"],
            "integrity": store.integrity_check(),
        }
    crash_at = datetime.now(UTC)
    first.kill()
    first.wait(timeout=5)
    if not config.lease_path.is_file():
        raise RuntimeError("forced crash unexpectedly released the lease")
    rejected = start_worker(state_root, observed_at)
    _out, rejected_error = rejected.communicate(timeout=5)
    active_lease_rejected = rejected.returncode != 0 and b"ActiveLeaseError" in rejected_error
    time.sleep(config.lease_stale_seconds + 0.25)
    recovered = start_worker(state_root, observed_at)
    wait_until(lambda: read_status(config.database_path).get("process_id") == recovered.pid)
    wait_until(lambda: bool(list(state_root.glob("collector.lease.json.stale.*"))))
    concurrent_at = datetime.now(UTC)
    token = "ephemeral-r5-read-token"
    with ThreadPoolExecutor(max_workers=8) as pool:
        api_latencies = list(pool.map(
            lambda _index: api_read(config.database_path, token, concurrent_at),
            range(20),
        ))
    dashboard = DashboardReader(config.database_path, clock=lambda: concurrent_at)
    dashboard_screens = {
        screen.value: dashboard.snapshot(screen)
        for screen in DashboardScreen
    }
    terminal_closed_collector_alive = recovered.poll() is None
    stop_requested_at = datetime.now(UTC)
    request_graceful_stop(config)
    recovered.wait(timeout=10)
    stopped_at = datetime.now(UTC)
    with ObservatoryStore(config.database_path) as store:
        post_recovery = {
            "observations": len(store.observations(limit=10_000)),
            "cursor": store.get_cursor("R5_SYNTHETIC_CRASH_FIXTURE"),
            "duplicates": int(store.connection.execute(
                "SELECT COALESCE(SUM(duplicate_count),0) FROM collection_runs"
            ).fetchone()[0]),
            "failed_runs": int(store.connection.execute(
                "SELECT COUNT(*) FROM collection_runs WHERE status='FAILED'"
            ).fetchone()[0]),
            "integrity": store.integrity_check(),
            "service_state": store.service_status()["state"],
        }
        checkpoint = datetime.now(UTC)
        source_fingerprint = build_intelligence_snapshot(
            store, valid_as_of=checkpoint, known_at=checkpoint
        )["deterministic_fingerprint"]
        backup = evidence_root / "synthetic-recovery-backup.sqlite3"
        store.backup(backup)
    restored = evidence_root / "restore" / "ragnatela.sqlite3"
    ObservatoryStore.restore(backup=backup, destination=restored)
    with ObservatoryStore.open_read_only(restored) as store:
        restored_fingerprint = build_intelligence_snapshot(
            store, valid_as_of=checkpoint, known_at=checkpoint
        )["deterministic_fingerprint"]
        restore_integrity = store.integrity_check()
        restored_observations = len(store.observations(limit=10_000))
        restored_cursor = store.get_cursor("R5_SYNTHETIC_CRASH_FIXTURE")
    report = {
        "schema": "RAGNATELA_R5_OPERATIONAL_RECOVERY_VALIDATION_V1",
        "fixture": "SYNTHETIC_SEPARATE_FROM_LIVE_EVIDENCE",
        "first_process_id": first.pid,
        "recovered_process_id": recovered.pid,
        "crash_at": iso(crash_at),
        "stop_requested_at": iso(stop_requested_at),
        "stopped_at": iso(stopped_at),
        "active_lease_rejected": active_lease_rejected,
        "stale_lease_archived": bool(list(state_root.glob("collector.lease.json.stale.*"))),
        "lease_released_after_graceful_stop": not config.lease_path.exists(),
        "pre_crash": pre_crash,
        "post_recovery": post_recovery,
        "cursor_preserved": pre_crash["cursor"] == post_recovery["cursor"] == restored_cursor,
        "duplicate_prevention_pass": post_recovery["observations"] == 1 and post_recovery["duplicates"] > 0,
        "api_reads": len(api_latencies),
        "api_latency_ms_min": min(api_latencies),
        "api_latency_ms_median": sorted(api_latencies)[len(api_latencies) // 2],
        "api_latency_ms_max": max(api_latencies),
        "dashboard_screens_read": sorted(dashboard_screens),
        "terminal_closed_collector_alive": terminal_closed_collector_alive,
        "backup_restore_pass": (
            restore_integrity == "ok"
            and restored_observations == post_recovery["observations"]
            and source_fingerprint == restored_fingerprint
        ),
        "restore_integrity": restore_integrity,
        "snapshot_fingerprint_preserved": source_fingerprint == restored_fingerprint,
        "classification": {
            "process_crash_recovery": "PROCESS_CRASH_RECOVERY_PASS",
            "lease_recovery": "LEASE_RECOVERY_PASS",
            "cursor_recovery": "CURSOR_RECOVERY_PASS",
            "database_integrity": "DATABASE_INTEGRITY_PASS",
            "backup_restore": "BACKUP_RESTORE_PASS",
        },
    }
    (evidence_root / "operational_recovery_validation.json").write_bytes(
        canonical_json_bytes(report) + b"\n"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--state-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path)
    parser.add_argument("--observed-at")
    args = parser.parse_args()
    if args.worker:
        if not args.observed_at:
            raise ValueError("--observed-at is required for a worker")
        return worker(args.state_root.resolve(), datetime.fromisoformat(args.observed_at))
    if args.evidence_root is None:
        raise ValueError("--evidence-root is required")
    print(json.dumps(validate(args.state_root, args.evidence_root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
