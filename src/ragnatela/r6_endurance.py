"""Receipt-gated, restart-safe R6 operational qualification harness."""

from __future__ import annotations

import csv
import http.client
import json
import os
import secrets
import statistics
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, make_server

from ragnatela.api import create_app
from ragnatela.canonical import canonical_json_bytes
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.live_processing import LiveRelationshipProcessor
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import iso
from ragnatela.observatory_providers import ObservatoryProvider
from ragnatela.observatory_service import CollectorService, now_utc, resource_metrics
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.operational_monitoring import (
    classify_operational_health,
    evaluate_operational_health,
    persist_alerts,
)
from ragnatela.ownership import CollectorOwnership, OwnershipSupervisor
from ragnatela.scoped_resources import ExclusiveWSGIServer, reserve_evidence_root, retain_resource_guards
from ragnatela.terminal_dashboard import SCREENS, DashboardReader

R6_PROTOCOL_VERSION_V1 = "RAGNATELA_R6_24H_PROTOCOL_V1"
R6_PROTOCOL_VERSION = "RAGNATELA_R6_24H_PROTOCOL_V2"
R6_AUTHORIZATION_SCHEMA_V1 = "RAGNATELA_R6_OWNER_AUTHORIZATION_V1"
R6_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_OWNER_AUTHORIZATION_V2"
R6_CHECKPOINT_SCHEMA = "RAGNATELA_R6_PRIVATE_CHECKPOINT_V1"
R6_LEDGER_SCHEMA = "RAGNATELA_R6_PUBLIC_EXECUTION_LEDGER_V1"
R6_SMOKE_AUTHORIZATION = "R6_ENGINEERING_SMOKE_AUTHORIZED_BY_TASK"
R6_FULL_DURATION_SECONDS = 86_400
R6_MAX_SMOKE_SECONDS = 300
R6_PROVIDER_IDS = (
    "OANDA_PRACTICE_CANDLES",
    "FEDERAL_RESERVE_BOARD_H10",
    "FEDERAL_RESERVE_BOARD_H15",
)
R6_SOURCE_CONFIGURATION = (
    "OANDA_XAUUSD_COMPLETED_M5",
    "OANDA_XAGUSD_COMPLETED_M5",
    "FEDERAL_RESERVE_H10_BROAD_NOMINAL_USD_D1",
    "FEDERAL_RESERVE_H15_US02Y_D1",
    "FEDERAL_RESERVE_H15_US10Y_D1",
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


def state_root_identity(path: Path) -> str:
    resolved = str(Path(path).expanduser().resolve()).casefold()
    return sha256(resolved.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class R6EndurancePlan:
    run_id: str
    mode: str
    duration_seconds: float
    poll_seconds: float
    sample_seconds: float
    checkpoint_seconds: float
    reader_probe_seconds: float
    backup_seconds: float
    candidate_commit: str
    api_port: int = 0
    authorization: str | None = None
    authorization_receipt: Path | None = None
    expenditure_ceiling_usd: Decimal = Decimal(0)
    expected_provider_ids: tuple[str, ...] = R6_PROVIDER_IDS

    def __post_init__(self) -> None:
        if not self.run_id or not all(character.isalnum() or character in "-_" for character in self.run_id):
            raise ValueError("run_id must contain only letters, digits, hyphen, or underscore")
        if self.mode not in {"SMOKE", "24H"}:
            raise ValueError("mode must be SMOKE or 24H")
        if len(self.candidate_commit) != 40 or any(
            character not in "0123456789abcdef" for character in self.candidate_commit
        ):
            raise ValueError("candidate_commit must be a lowercase 40-character Git SHA")
        intervals = (
            self.poll_seconds,
            self.sample_seconds,
            self.checkpoint_seconds,
            self.reader_probe_seconds,
            self.backup_seconds,
        )
        if min(intervals) <= 0:
            raise ValueError("all R6 intervals must be positive")
        if not 0 <= self.api_port <= 65535:
            raise ValueError("api_port must be between 0 and 65535")
        if self.expenditure_ceiling_usd != 0:
            raise ValueError("R6 expenditure ceiling must be exactly zero")
        if self.mode == "SMOKE":
            if not 0 < self.duration_seconds <= R6_MAX_SMOKE_SECONDS:
                raise ValueError("R6 smoke duration must be in (0, 300] seconds")
            if self.authorization != R6_SMOKE_AUTHORIZATION:
                raise PermissionError(f"explicit {R6_SMOKE_AUTHORIZATION} authorization is required")
            if self.authorization_receipt is not None:
                raise ValueError("smoke runs do not consume an owner 24-hour authorization receipt")
        else:
            if self.duration_seconds != R6_FULL_DURATION_SECONDS:
                raise ValueError("R6 24H mode requires exactly 86,400 seconds")
            if self.authorization_receipt is None:
                raise PermissionError("a separate R6 owner authorization receipt is required")

    def fingerprint(self, config: ObservatoryConfig, provider_ids: tuple[str, ...]) -> str:
        payload = {
            "schema": R6_PROTOCOL_VERSION,
            "run_id": self.run_id,
            "mode": self.mode,
            "duration_seconds": self.duration_seconds,
            "poll_seconds": self.poll_seconds,
            "sample_seconds": self.sample_seconds,
            "checkpoint_seconds": self.checkpoint_seconds,
            "reader_probe_seconds": self.reader_probe_seconds,
            "backup_seconds": self.backup_seconds,
            "candidate_commit": self.candidate_commit,
            "expected_provider_ids": list(self.expected_provider_ids),
            "configured_provider_ids": list(provider_ids),
            "state_root_identity": state_root_identity(config.state_root),
            "observatory": {
                "heartbeat_seconds": config.heartbeat_seconds,
                "lease_stale_seconds": config.lease_stale_seconds,
                "reconnect_attempts": config.reconnect_attempts,
                "reconnect_base_seconds": config.reconnect_base_seconds,
                "circuit_failure_threshold": config.circuit_failure_threshold,
                "circuit_reset_seconds": config.circuit_reset_seconds,
                "queue_limit": config.queue_limit,
            },
            "expenditure_ceiling_usd": "0",
        }
        return sha256(canonical_json_bytes(payload)).hexdigest()


def _read_authorization_receipt(path: Path) -> dict[str, Any]:
    receipt_path = Path(path).expanduser().resolve()
    if not receipt_path.is_file():
        raise PermissionError("R6 owner authorization receipt is absent")
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise PermissionError("R6 owner authorization receipt is invalid") from exc
    if not isinstance(receipt, dict):
        raise PermissionError("R6 owner authorization receipt must be a JSON object")
    return receipt


def validate_owner_authorization(
    *,
    plan: R6EndurancePlan,
    config: ObservatoryConfig,
    provider_ids: tuple[str, ...],
    evidence_root: Path,
    environment: Mapping[str, str] | None = None,
) -> str | None:
    """Validate every separately required owner decision and return its SHA-256."""
    if plan.mode == "SMOKE":
        return None
    if plan.authorization_receipt is None:
        raise PermissionError("R6 owner authorization receipt is absent")
    receipt_path = Path(plan.authorization_receipt).expanduser().resolve()
    receipt = _read_authorization_receipt(receipt_path)
    required = {
        "schema": R6_AUTHORIZATION_SCHEMA,
        "decision": "AUTHORIZED",
        "protocol_version": R6_PROTOCOL_VERSION,
        "approved_run_id": plan.run_id,
        "candidate_commit": plan.candidate_commit,
        "source_configuration": list(R6_SOURCE_CONFIGURATION),
        "provider_ids": list(plan.expected_provider_ids),
        "state_root_identity": state_root_identity(config.state_root),
        "private_evidence_root_identity": state_root_identity(evidence_root),
        "maximum_duration_seconds": R6_FULL_DURATION_SECONDS,
        "credential_source": "WINDOWS_CREDENTIAL_MANAGER",
        "supervision_and_stop": "CHECKPOINTED_LOOPBACK_SUPERVISION_AND_STOP_FILE",
        "permitted_recovery_behavior": "BOUNDED_RETRY_CIRCUIT_BREAKER_AND_THREE_TASK_RESTARTS",
        "data_collection_scope": "READ_ONLY_FIVE_SOURCE_RESEARCH",
        "expenditure_ceiling_usd": "0",
        "execution_environment": "WINDOWS",
        "trading_execution_authorization": "NONE",
        "ownership_safety": "SQLITE_GENERATION_FENCING_AND_BOUNDED_HEARTBEAT_V2",
    }
    mismatches = [key for key, value in required.items() if receipt.get(key) != value]
    if tuple(provider_ids) != plan.expected_provider_ids:
        mismatches.append("configured_provider_ids")
    values = os.environ if environment is None else environment
    if values.get("RAGNATELA_OANDA_CREDENTIAL_SOURCE") != "WINDOWS_CREDENTIAL_MANAGER":
        mismatches.append("runtime_credential_source")
    approved_at = receipt.get("approved_at")
    try:
        parsed = datetime.fromisoformat(str(approved_at))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError
    except ValueError:
        mismatches.append("approved_at")
    if mismatches:
        raise PermissionError("R6 owner authorization mismatch: " + ",".join(sorted(set(mismatches))))
    return sha256(receipt_path.read_bytes()).hexdigest()


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        return


def _atomic_json(path: Path, payload: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(canonical_json_bytes(payload) + b"\n")
    temporary.replace(path)


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: tuple[str, ...]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    all_fields = list(fields)
    for row in rows:
        for key in row:
            if key not in all_fields:
                all_fields.append(key)
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=all_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(len(ordered) * fraction + 0.999999) - 1))
    return ordered[index]


def _distribution(values: list[float]) -> dict[str, float | None]:
    return {
        "median": statistics.median(values) if values else None,
        "p95": _percentile(values, 0.95),
        "p99": _percentile(values, 0.99) if len(values) >= 100 else None,
        "maximum": max(values) if values else None,
    }


def _counts(store: ObservatoryStore) -> dict[str, int]:
    return {
        "observations": int(store.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0]),
        "relationships": int(store.connection.execute("SELECT COUNT(*) FROM relationships").fetchone()[0]),
        "graph_edges": int(store.connection.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0]),
        "prospective_events": int(
            store.connection.execute("SELECT COUNT(*) FROM prospective_events").fetchone()[0]
        ),
        "prospective_outcomes": int(
            store.connection.execute("SELECT COUNT(*) FROM prospective_outcomes").fetchone()[0]
        ),
        "provider_requests": int(
            store.connection.execute("SELECT COUNT(*) FROM provider_requests").fetchone()[0]
        ),
        "data_gaps": int(store.connection.execute("SELECT COUNT(*) FROM data_gaps").fetchone()[0]),
    }


def _cursor_manifest(store: ObservatoryStore) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in store.connection.execute(
            "SELECT provider,stream,cursor,updated_at FROM provider_cursors ORDER BY provider,stream"
        )
    ]


def _api_request(port: int, token: str | None, path: str, *, method: str = "GET") -> tuple[int, float, int]:
    started = time.perf_counter()
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    try:
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        body = response.read()
        return int(response.status), (time.perf_counter() - started) * 1000, len(body)
    finally:
        connection.close()


def _probe_readers(
    database: Path,
    port: int,
    token: str,
    lease_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    lease_before = json.loads(lease_path.read_text(encoding="utf-8"))

    def get(path: str) -> dict[str, Any]:
        status, latency, response_bytes = _api_request(port, token, path)
        return {
            "path": path,
            "method": "GET",
            "status": status,
            "latency_ms": round(latency, 6),
            "response_bytes": response_bytes,
        }

    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="ragnatela-r6-api-probe") as executor:
        api_rows = list(executor.map(get, API_PATHS))
    unauthorized, latency, response_bytes = _api_request(port, None, "/v1/assets")
    api_rows.append(
        {
            "path": "/v1/assets",
            "method": "GET_UNAUTHENTICATED",
            "status": unauthorized,
            "latency_ms": round(latency, 6),
            "response_bytes": response_bytes,
        }
    )
    read_only, latency, response_bytes = _api_request(port, token, "/v1/intelligence/latest", method="POST")
    api_rows.append(
        {
            "path": "/v1/intelligence/latest",
            "method": "POST",
            "status": read_only,
            "latency_ms": round(latency, 6),
            "response_bytes": response_bytes,
        }
    )
    reader = DashboardReader(database)
    snapshots = [reader.snapshot(screen) for screen in SCREENS]
    lease_after = json.loads(lease_path.read_text(encoding="utf-8"))
    identity_fields = ("owner_id", "token_hash", "generation", "authority")
    return api_rows, {
        "screen_count": len(snapshots),
        "screen_names": [row["screen"] for row in snapshots],
        "database_lease_unchanged": all(
            lease_before.get(field) == lease_after.get(field) for field in identity_fields
        ),
    }


def _backup_restore(store: ObservatoryStore, evidence_root: Path, label: str) -> dict[str, Any]:
    backup = evidence_root / f"private-{label}-backup.sqlite3"
    restored = evidence_root / f"private-{label}-restore.sqlite3"
    for path in (backup, restored):
        if path.exists():
            raise FileExistsError(f"backup validation target already exists: {path.name}")
    source_counts = _counts(store)
    source_cursors = _cursor_manifest(store)
    moment = datetime.now(UTC)
    source_snapshot = build_intelligence_snapshot(
        store, valid_as_of=moment, known_at=moment, generated_at=moment
    )["deterministic_fingerprint"]
    store.backup(backup)
    ObservatoryStore.restore(backup=backup, destination=restored)
    with ObservatoryStore.open_read_only(restored) as restored_store:
        restored_counts = _counts(restored_store)
        restored_cursors = _cursor_manifest(restored_store)
        restored_snapshot = build_intelligence_snapshot(
            restored_store, valid_as_of=moment, known_at=moment, generated_at=moment
        )["deterministic_fingerprint"]
        integrity = restored_store.integrity_check()
    passed = (
        integrity == "ok"
        and source_counts == restored_counts
        and source_cursors == restored_cursors
        and source_snapshot == restored_snapshot
    )
    return {
        "pass": passed,
        "integrity": integrity,
        "counts_preserved": source_counts == restored_counts,
        "cursors_preserved": source_cursors == restored_cursors,
        "snapshot_fingerprint_preserved": source_snapshot == restored_snapshot,
        "backup_bytes": backup.stat().st_size,
        "backup_sha256": sha256(backup.read_bytes()).hexdigest(),
    }


def _checkpoint_paths(evidence_root: Path) -> dict[str, Path]:
    return {
        "private": evidence_root / "R6_24H_PRIVATE_CHECKPOINT.json",
        "ledger": evidence_root / "R6_24H_EXECUTION_LEDGER.json",
        "resources": evidence_root / "R6_RESOURCE_TIMELINE.csv",
        "health": evidence_root / "R6_HEALTH_TIMELINE.csv",
        "sources": evidence_root / "R6_SOURCE_COVERAGE.csv",
        "api": evidence_root / "R6_API_TIMELINE.csv",
        "terminal": evidence_root / "R6_TERMINAL_TIMELINE.csv",
    }


def _source_coverage(store: ObservatoryStore, started_at: datetime) -> list[dict[str, Any]]:
    rows = store.connection.execute(
        """SELECT source,instrument,timeframe,COUNT(*) AS accepted_records,
        MIN(source_timestamp) AS first_source_timestamp,MAX(source_timestamp) AS last_source_timestamp
        FROM observations WHERE receipt_timestamp>=?
        GROUP BY source,instrument,timeframe ORDER BY source,instrument,timeframe""",
        (iso(started_at),),
    ).fetchall()
    return [dict(row) for row in rows]


@retain_resource_guards
def run_r6_qualification(
    *,
    plan: R6EndurancePlan,
    config: ObservatoryConfig,
    providers: tuple[ObservatoryProvider, ...],
    evidence_root: Path,
    resume: bool = False,
    environment: Mapping[str, str] | None = None,
    clock: Callable[[], datetime] = now_utc,
    monotonic: Callable[[], float] = time.monotonic,
    sleeper: Callable[[float], None] = time.sleep,
    resource_scope: ExitStack,
) -> dict[str, Any]:
    """Execute one fixed-deadline segment; resume never moves the original deadline."""
    evidence_root = Path(evidence_root).expanduser().resolve()
    provider_ids = tuple(provider.provider_id for provider in providers)
    fingerprint = plan.fingerprint(config, provider_ids)
    receipt_sha256 = validate_owner_authorization(
        plan=plan,
        config=config,
        provider_ids=provider_ids,
        evidence_root=evidence_root,
        environment=environment,
    )
    resource_scope.enter_context(reserve_evidence_root(evidence_root))
    evidence_root.mkdir(parents=True, exist_ok=True)
    config.ensure_directories()
    runtime_environment = os.environ if environment is None else environment
    credential_source = runtime_environment.get("RAGNATELA_OANDA_CREDENTIAL_SOURCE", "NOT_CONFIGURED")
    paths = _checkpoint_paths(evidence_root)
    started_now = clock().astimezone(UTC)
    checkpoint: dict[str, Any]
    if paths["private"].exists():
        if not resume:
            raise FileExistsError("R6 checkpoint exists; --resume is required")
        checkpoint = json.loads(paths["private"].read_text(encoding="utf-8"))
        if checkpoint.get("schema") != R6_CHECKPOINT_SCHEMA:
            raise ValueError("unsupported R6 checkpoint schema")
        if checkpoint.get("config_fingerprint") != fingerprint or checkpoint.get("run_id") != plan.run_id:
            raise PermissionError("R6 checkpoint identity does not match the frozen plan")
        if checkpoint.get("status") == "COMPLETED":
            raise RuntimeError("R6 run already completed")
        started_at = datetime.fromisoformat(checkpoint["started_at"])
        deadline = datetime.fromisoformat(checkpoint["deadline"])
        prior_elapsed = float(checkpoint["elapsed_seconds"])
        prior_uptime = float(checkpoint.get("collector_uptime_seconds", 0))
        original_initial_counts = dict(checkpoint["initial_counts"])
        segment_count = int(checkpoint["segment_count"]) + 1
    else:
        if resume:
            raise FileNotFoundError("R6 --resume requested without a checkpoint")
        if any(paths[name].exists() for name in ("ledger", "resources", "health", "api", "terminal")):
            raise FileExistsError("R6 evidence files already exist for a new run")
        started_at = started_now
        deadline = started_at + timedelta(seconds=plan.duration_seconds)
        prior_elapsed = 0.0
        prior_uptime = 0.0
        original_initial_counts = {}
        segment_count = 1
    initial_monotonic = monotonic()
    wall_elapsed = max(0.0, (started_now - started_at).total_seconds())
    elapsed = max(prior_elapsed, wall_elapsed)
    initial_counts: dict[str, int]
    final_counts: dict[str, int] = {}
    resources: list[dict[str, Any]] = []
    health_rows: list[dict[str, Any]] = []
    api_rows: list[dict[str, Any]] = []
    terminal_rows: list[dict[str, Any]] = []
    backups: list[dict[str, Any]] = []
    timeline = list(checkpoint.get("timeline", [])) if paths["private"].exists() else []
    timeline.append({"state": "RUNNING" if segment_count == 1 else "RESUMED", "at": iso(started_now)})
    administrative_stop = False
    completed = False
    api_token = secrets.token_urlsafe(32)
    service = CollectorService(
        config, providers, processor=LiveRelationshipProcessor(), clock=clock, sleeper=sleeper
    )
    ownership = CollectorOwnership(
        config.database_path,
        config.lease_path,
        stale_seconds=config.lease_stale_seconds,
        clock=clock,
    )
    server = None
    thread = None

    def current_elapsed() -> float:
        return max(
            prior_elapsed + max(0.0, monotonic() - initial_monotonic),
            max(0.0, (clock().astimezone(UTC) - started_at).total_seconds()),
        )

    def current_uptime() -> float:
        return prior_uptime + max(0.0, monotonic() - initial_monotonic)

    def persist(status: str, store: ObservatoryStore) -> None:
        nonlocal elapsed
        elapsed = min(plan.duration_seconds, current_elapsed())
        private = {
            "schema": R6_CHECKPOINT_SCHEMA,
            "run_id": plan.run_id,
            "status": status,
            "config_fingerprint": fingerprint,
            "started_at": iso(started_at),
            "deadline": iso(deadline),
            "elapsed_seconds": round(elapsed, 6),
            "collector_uptime_seconds": round(current_uptime(), 6),
            "segment_count": segment_count,
            "initial_counts": initial_counts,
            "timeline": timeline,
        }
        _atomic_json(paths["private"], private)
        public = {
            "schema": R6_LEDGER_SCHEMA,
            "protocol_version": R6_PROTOCOL_VERSION,
            "run_id": plan.run_id,
            "mode": plan.mode,
            "status": status,
            "candidate_commit": plan.candidate_commit,
            "config_fingerprint": fingerprint,
            "authorization_receipt_sha256": receipt_sha256,
            "started_at": iso(started_at),
            "deadline": iso(deadline),
            "planned_duration_seconds": plan.duration_seconds,
            "actual_elapsed_seconds": round(elapsed, 6),
            "segment_count": segment_count,
            "state_root_identity": state_root_identity(config.state_root),
            "credential_source_classification": credential_source,
            "configured_provider_ids": list(provider_ids),
            "timeline": timeline,
            "current_counts": _counts(store),
            "expenditure_ceiling_usd": "0",
        }
        _atomic_json(paths["ledger"], public)
        _write_csv(paths["resources"], resources, ("sampled_at", "elapsed_seconds"))
        _write_csv(paths["health"], health_rows, ("sampled_at", "elapsed_seconds", "status", "alert_count"))
        _write_csv(paths["api"], api_rows, ("sampled_at", "path", "method", "status", "latency_ms"))
        _write_csv(paths["terminal"], terminal_rows, ("sampled_at", "screen_count"))

    try:
        with (
            ownership,
            ObservatoryStore.open_collector(
                config.database_path,
                ownership.fence,
                clock=clock,  # type: ignore[arg-type]
            ) as store,
            OwnershipSupervisor(ownership, interval_seconds=config.heartbeat_seconds) as supervisor,
        ):
            if ownership.fence is None:
                raise RuntimeError("R6 ownership acquisition returned no fence")
            service._ownership_supervisor = supervisor
            segment_initial_counts = _counts(store)
            initial_counts = original_initial_counts or segment_initial_counts
            server = make_server(
                "127.0.0.1",
                plan.api_port,
                create_app(database_path=config.database_path, api_token=api_token),
                server_class=ExclusiveWSGIServer,
                handler_class=_QuietHandler,
            )
            thread = threading.Thread(target=server.serve_forever, name="ragnatela-r6-api", daemon=True)
            thread.start()
            api_port = int(server.server_port)
            now_mono = monotonic()
            next_cycle = now_mono
            next_sample = now_mono
            next_checkpoint = now_mono
            next_reader = now_mono
            next_backup = now_mono + plan.backup_seconds
            while True:
                supervisor.renew_if_due()
                elapsed = current_elapsed()
                if elapsed >= plan.duration_seconds or clock().astimezone(UTC) >= deadline:
                    completed = True
                    break
                if config.stop_path.exists():
                    administrative_stop = True
                    timeline.append({"state": "EMERGENCY_STOP_OBSERVED", "at": iso(clock())})
                    break
                now_mono = monotonic()
                if now_mono >= next_cycle:
                    service.run_once(store, as_of=clock())
                    expenditure = sum(
                        (
                            Decimal(str(row[0]))
                            for row in store.connection.execute(
                                "SELECT estimated_expenditure_usd FROM provider_requests"
                            )
                        ),
                        Decimal(0),
                    )
                    if expenditure > plan.expenditure_ceiling_usd:
                        raise RuntimeError("zero expenditure ceiling exceeded")
                    next_cycle += plan.poll_seconds
                if now_mono >= next_sample:
                    sampled_at = clock()
                    metrics = resource_metrics(config, store=store)
                    metrics["cpu_utilization_percent"] = (
                        None
                        if not resources
                        else round(
                            max(
                                0.0,
                                float(metrics["process_cpu_seconds"])
                                - float(resources[-1]["process_cpu_seconds"]),
                            )
                            / max(
                                0.000001,
                                float(metrics["process_lifetime_seconds"])
                                - float(resources[-1]["process_lifetime_seconds"]),
                            )
                            * 100,
                            6,
                        )
                    )
                    resources.append(
                        {"sampled_at": iso(sampled_at), "elapsed_seconds": round(elapsed, 6), **metrics}
                    )
                    alerts = evaluate_operational_health(
                        store,
                        now=sampled_at,
                        database_path=config.database_path,
                        cursor_stale_seconds=28_800,
                    )
                    persist_alerts(store, alerts)
                    health = classify_operational_health(
                        store,
                        now=sampled_at,
                        heartbeat_stale_seconds=max(120, int(plan.poll_seconds * 2)),
                    )
                    health_rows.append(
                        {
                            "sampled_at": iso(sampled_at),
                            "elapsed_seconds": round(elapsed, 6),
                            "status": health["status"],
                            "alert_count": len(alerts),
                        }
                    )
                    next_sample += plan.sample_seconds
                if now_mono >= next_reader:
                    sampled_at = iso(clock())
                    probe_rows, terminal = _probe_readers(
                        config.database_path, api_port, api_token, config.lease_path
                    )
                    api_rows.extend({"sampled_at": sampled_at, **row} for row in probe_rows)
                    terminal_rows.append({"sampled_at": sampled_at, **terminal})
                    next_reader += plan.reader_probe_seconds
                if now_mono >= next_backup:
                    backups.append(
                        _backup_restore(store, evidence_root, f"segment-{segment_count}-{len(backups) + 1}")
                    )
                    next_backup += plan.backup_seconds
                if now_mono >= next_checkpoint:
                    persist("RUNNING", store)
                    next_checkpoint += plan.checkpoint_seconds
                nearest = min(next_cycle, next_sample, next_checkpoint, next_reader, next_backup)
                sleeper(max(0.0, min(0.25, nearest - monotonic())))
            timeline.append({"state": "STOP_REQUESTED", "at": iso(clock())})
            supervisor.assert_healthy()
            store.heartbeat(
                service_id=service.service_id,
                process_id=os.getpid(),
                started_at=service.started_at,
                heartbeat_at=clock(),
                state="STOP_REQUESTED",
                metrics=resource_metrics(config, store=store),
            )
            final_backup = _backup_restore(store, evidence_root, f"segment-{segment_count}-final")
            backups.append(final_backup)
            timeline.append({"state": "FINAL_CHECKPOINT", "at": iso(clock())})
            store.heartbeat(
                service_id=service.service_id,
                process_id=os.getpid(),
                started_at=service.started_at,
                heartbeat_at=clock(),
                state="FINAL_CHECKPOINT",
                metrics=resource_metrics(config, store=store),
            )
            final_counts = _counts(store)
            source_rows = _source_coverage(store, started_at)
            _write_csv(
                paths["sources"], source_rows, ("source", "instrument", "timeframe", "accepted_records")
            )
            integrity = store.integrity_check()
            api_latencies = [float(row["latency_ms"]) for row in api_rows]
            api_distribution = _distribution(api_latencies)
            expected_statuses = all(
                (row["method"] == "GET" and int(row["status"]) == 200)
                or (row["method"] == "GET_UNAUTHENTICATED" and int(row["status"]) == 401)
                or (row["method"] == "POST" and int(row["status"]) == 405)
                for row in api_rows
            )
            missing_providers = sorted(set(plan.expected_provider_ids) - set(provider_ids))
            request_providers = {
                str(row[0])
                for row in store.connection.execute(
                    "SELECT DISTINCT provider FROM provider_requests WHERE started_at>=?",
                    (iso(started_at),),
                )
            }
            source_request_coverage = set(plan.expected_provider_ids).issubset(request_providers)
            unexpected_provider_failures = int(
                store.connection.execute(
                    "SELECT COUNT(*) FROM collection_runs WHERE started_at>=? AND status='FAILED'",
                    (iso(started_at),),
                ).fetchone()[0]
            )
            gates = {
                "full_duration_completed": completed,
                "no_administrative_stop": not administrative_stop,
                "provider_registry_complete": not missing_providers,
                "sqlite_integrity": integrity == "ok",
                "backup_restore": bool(backups) and all(row["pass"] for row in backups),
                "api_authenticated_read_only": bool(api_rows) and expected_statuses,
                "terminal_independence": bool(terminal_rows)
                and all(
                    int(row["screen_count"]) == len(SCREENS) and bool(row["database_lease_unchanged"])
                    for row in terminal_rows
                ),
                "source_request_coverage": plan.mode == "SMOKE" or source_request_coverage,
                "no_unexpected_provider_failures": unexpected_provider_failures == 0,
                "api_latency_within_frozen_limits": (
                    api_distribution["p95"] is not None
                    and float(api_distribution["p95"]) <= 250
                    and api_distribution["maximum"] is not None
                    and float(api_distribution["maximum"]) <= 1000
                ),
                "zero_expenditure": True,
            }
            passed = all(gates.values())
            classification = (
                "R6_24H_ENDURANCE_PASS"
                if plan.mode == "24H" and passed
                else "R6_ENGINEERING_SMOKE_PASS"
                if plan.mode == "SMOKE" and passed
                else "R6_24H_ENDURANCE_PARTIAL"
                if plan.mode == "24H" and elapsed > 0
                else "R6_ENGINEERING_SMOKE_PARTIAL"
            )
            supervisor.assert_healthy()
            store.heartbeat(
                service_id=service.service_id,
                process_id=os.getpid(),
                started_at=service.started_at,
                heartbeat_at=clock(),
                state="STOPPED",
                metrics=resource_metrics(config, store=store),
            )
            timeline.append({"state": "STOPPED", "at": iso(clock())})
            summary = {
                "classification": classification,
                "run_id": plan.run_id,
                "mode": plan.mode,
                "started_at": iso(started_at),
                "finished_at": iso(clock()),
                "planned_duration_seconds": plan.duration_seconds,
                "actual_elapsed_seconds": round(min(plan.duration_seconds, current_elapsed()), 6),
                "collector_uptime_seconds": round(min(plan.duration_seconds, current_uptime()), 6),
                "segment_count": segment_count,
                "configured_provider_ids": list(provider_ids),
                "missing_provider_ids": missing_providers,
                "initial_counts": initial_counts,
                "final_counts": final_counts,
                "provider_requests": final_counts["provider_requests"] - initial_counts["provider_requests"],
                "authentic_observations_received": int(
                    store.connection.execute(
                        "SELECT COALESCE(SUM(record_count),0) FROM provider_requests WHERE started_at>=?",
                        (iso(started_at),),
                    ).fetchone()[0]
                ),
                "new_observations_persisted": final_counts["observations"] - initial_counts["observations"],
                "duplicates_prevented": int(
                    store.connection.execute(
                        "SELECT COALESCE(SUM(duplicate_count),0) FROM collection_runs WHERE started_at>=?",
                        (iso(started_at),),
                    ).fetchone()[0]
                ),
                "new_gaps": final_counts["data_gaps"] - initial_counts["data_gaps"],
                "open_gaps_at_finish": int(
                    store.connection.execute(
                        "SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL"
                    ).fetchone()[0]
                ),
                "unexpected_provider_failures": unexpected_provider_failures,
                "source_request_coverage": source_request_coverage,
                "sqlite_integrity": integrity,
                "api_requests": len(api_rows),
                "api_latency_ms": api_distribution,
                "resource_samples": len(resources),
                "peak_working_set_bytes": max(
                    (int(row["process_memory_bytes"]) for row in resources), default=None
                ),
                "maximum_wal_bytes": max((int(row["wal_bytes"]) for row in resources), default=None),
                "database_growth_bytes": (
                    int(resources[-1]["database_bytes"]) - int(resources[0]["database_bytes"])
                    if len(resources) >= 2
                    else 0
                ),
                "backup_restore": backups,
                "gates": gates,
                "expenditure_usd": "0",
            }
            persist("COMPLETED" if completed else "STOPPED_EARLY", store)
            ledger = json.loads(paths["ledger"].read_text(encoding="utf-8"))
            ledger["summary"] = summary
            ledger["status"] = classification
            _atomic_json(paths["ledger"], ledger)
            checkpoint = json.loads(paths["private"].read_text(encoding="utf-8"))
            checkpoint["status"] = "COMPLETED" if completed else "STOPPED_EARLY"
            _atomic_json(paths["private"], checkpoint)
            return summary
    finally:
        service._ownership_supervisor = None
        del api_token
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)


__all__ = [
    "R6_AUTHORIZATION_SCHEMA",
    "R6_AUTHORIZATION_SCHEMA_V1",
    "R6_FULL_DURATION_SECONDS",
    "R6_MAX_SMOKE_SECONDS",
    "R6_PROTOCOL_VERSION",
    "R6_PROTOCOL_VERSION_V1",
    "R6_SMOKE_AUTHORIZATION",
    "R6_SOURCE_CONFIGURATION",
    "R6EndurancePlan",
    "run_r6_qualification",
    "state_root_identity",
    "validate_owner_authorization",
]
