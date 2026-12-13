"""Bounded, explicitly authorized endurance evidence harness."""

from __future__ import annotations

import csv
import os
import statistics
import time
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.live_processing import LiveRelationshipProcessor
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import iso
from ragnatela.observatory_providers import ObservatoryProvider
from ragnatela.observatory_service import (
    CollectorService,
    now_utc,
    resource_metrics,
)
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.operational_monitoring import (
    classify_operational_health,
    evaluate_operational_health,
    persist_alerts,
)
from ragnatela.ownership import CollectorOwnership, OwnershipSupervisor
from ragnatela.scoped_resources import reserve_evidence_root, retain_resource_guards

BOUNDED_AUTHORIZATION = "R5_BOUNDED_SUPERVISED"
SOAK_AUTHORIZATION = "R5_OWNER_APPROVED_24H_SOAK"
QUALIFIED_PROVIDER_IDS = (
    "OANDA_PRACTICE_CANDLES",
    "FEDERAL_RESERVE_BOARD_H10",
    "FEDERAL_RESERVE_BOARD_H15",
)


@dataclass(frozen=True, slots=True)
class EndurancePlan:
    run_id: str
    duration_seconds: float
    poll_seconds: float
    sample_seconds: float
    checkpoint_seconds: float
    authorization: str
    expected_provider_ids: tuple[str, ...] = QUALIFIED_PROVIDER_IDS
    expenditure_ceiling_usd: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        if not self.run_id or not all(character.isalnum() or character in "-_" for character in self.run_id):
            raise ValueError("run_id must contain only letters, digits, hyphen, or underscore")
        if self.duration_seconds <= 0:
            raise ValueError("duration must be positive")
        if self.duration_seconds > 14_400 and self.duration_seconds != 86_400:
            raise ValueError("only a bounded run up to four hours or the fixed 24-hour soak is supported")
        required = SOAK_AUTHORIZATION if self.duration_seconds == 86_400 else BOUNDED_AUTHORIZATION
        if self.authorization != required:
            raise PermissionError(f"explicit {required} authorization is required")
        if min(self.poll_seconds, self.sample_seconds, self.checkpoint_seconds) <= 0:
            raise ValueError("poll, sample, and checkpoint intervals must be positive")
        if self.expenditure_ceiling_usd != 0:
            raise ValueError("R5 expenditure ceiling must be exactly zero")
        if not self.expected_provider_ids:
            raise ValueError("expected providers must be frozen before execution")

    def fingerprint(self, config: ObservatoryConfig, provider_ids: tuple[str, ...]) -> str:
        payload = {
            "schema": "RAGNATELA_R5_ENDURANCE_PLAN_V1",
            "run_id": self.run_id,
            "duration_seconds": self.duration_seconds,
            "poll_seconds": self.poll_seconds,
            "sample_seconds": self.sample_seconds,
            "checkpoint_seconds": self.checkpoint_seconds,
            "expected_provider_ids": list(self.expected_provider_ids),
            "configured_provider_ids": list(provider_ids),
            "expenditure_ceiling_usd": "0",
            "observatory": {
                "poll_seconds": config.poll_seconds,
                "heartbeat_seconds": config.heartbeat_seconds,
                "lease_stale_seconds": config.lease_stale_seconds,
                "reconnect_attempts": config.reconnect_attempts,
                "circuit_failure_threshold": config.circuit_failure_threshold,
                "circuit_reset_seconds": config.circuit_reset_seconds,
                "queue_limit": config.queue_limit,
            },
        }
        return sha256(canonical_json_bytes(payload)).hexdigest()


@dataclass(slots=True)
class FaultInjectingProvider:
    """Adapter-level bounded outage used only when explicitly constructed by validation."""

    delegate: ObservatoryProvider
    fail_calls: frozenset[int]
    exception_factory: Callable[[], Exception] = lambda: ConnectionError("R5_INJECTED_NETWORK_FAILURE")
    calls: int = 0
    provider_id: str = field(init=False)
    minimum_interval_seconds: float = field(init=False)

    def __post_init__(self) -> None:
        self.provider_id = self.delegate.provider_id
        self.minimum_interval_seconds = self.delegate.minimum_interval_seconds

    def collect(self, **kwargs: Any):
        self.calls += 1
        if self.calls in self.fail_calls:
            raise self.exception_factory()
        return self.delegate.collect(**kwargs)

    def drain_request_ledger(self) -> list[dict[str, Any]]:
        drain = getattr(self.delegate, "drain_request_ledger", None)
        return [] if drain is None else list(drain())


class EnduranceEvidence:
    def __init__(self, root: Path, *, plan: EndurancePlan, config_fingerprint: str) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_absolute():
            raise ValueError("evidence root must be absolute")
        self.root.mkdir(parents=True, exist_ok=True)
        self.plan = plan
        self.config_fingerprint = config_fingerprint
        self.cycles: list[dict[str, Any]] = []
        self.resources: list[dict[str, Any]] = []
        self.health: list[dict[str, Any]] = []
        self.timeline: list[dict[str, Any]] = []
        self.summary: dict[str, Any] = {}

    def state(self, state: str, at: datetime) -> None:
        self.timeline.append({"state": state, "at": iso(at)})

    @staticmethod
    def _atomic_bytes(path: Path, data: bytes) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)

    def checkpoint(self) -> None:
        ledger = {
            "schema": "RAGNATELA_R5_FOUR_HOUR_EXECUTION_LEDGER_V1",
            "run_id": self.plan.run_id,
            "config_fingerprint": self.config_fingerprint,
            "planned_duration_seconds": self.plan.duration_seconds,
            "expenditure_ceiling_usd": "0",
            "timeline": self.timeline,
            "cycles": self.cycles,
            "summary": self.summary,
        }
        self._atomic_bytes(
            self.root / "FOUR_HOUR_EXECUTION_LEDGER.json",
            canonical_json_bytes(ledger) + b"\n",
        )
        self._write_csv(self.root / "FOUR_HOUR_RESOURCE_PROFILE.csv", self.resources)
        self._write_csv(self.root / "FOUR_HOUR_HEALTH_TIMELINE.csv", self.health)

    def source_coverage(self, rows: list[dict[str, Any]]) -> None:
        self._write_csv(self.root / "FOUR_HOUR_SOURCE_COVERAGE.csv", rows)

    @classmethod
    def _write_csv(cls, path: Path, rows: list[dict[str, Any]]) -> None:
        fields = sorted({key for row in rows for key in row})
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields or ["status"], extrasaction="ignore")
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
        "data_gaps",
    )
    return {
        table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in tables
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


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) * percentile + 0.999999) - 1)))
    return ordered[index]


def _resource_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for field_name in ("process_memory_bytes", "process_cpu_seconds", "database_bytes", "wal_bytes"):
        values = [float(row[field_name]) for row in rows if row.get(field_name) is not None]
        result[field_name] = {
            "median": None if not values else statistics.median(values),
            "p95": _percentile(values, 0.95),
            "maximum": None if not values else max(values),
        }
    return result


@retain_resource_guards
def run_bounded_endurance(
    *,
    plan: EndurancePlan,
    config: ObservatoryConfig,
    providers: tuple[ObservatoryProvider, ...],
    evidence_root: Path,
    clock: Callable[[], datetime] = now_utc,
    monotonic: Callable[[], float] = time.monotonic,
    sleeper: Callable[[float], None] = time.sleep,
    resource_scope: ExitStack,
) -> dict[str, Any]:
    """Run one fixed window; never restart itself and never exceed the frozen deadline."""
    provider_ids = tuple(provider.provider_id for provider in providers)
    config_fingerprint = plan.fingerprint(config, provider_ids)
    resource_scope.enter_context(reserve_evidence_root(evidence_root))
    config.ensure_directories()
    evidence = EnduranceEvidence(
        evidence_root,
        plan=plan,
        config_fingerprint=config_fingerprint,
    )
    service = CollectorService(
        config,
        providers,
        processor=LiveRelationshipProcessor(),
        clock=clock,
        sleeper=sleeper,
    )
    ownership = CollectorOwnership(
        config.database_path,
        config.lease_path,
        stale_seconds=config.lease_stale_seconds,
        clock=clock,
        before_activation=lambda: config.stop_path.unlink(missing_ok=True),
    )
    started_utc = clock().astimezone(UTC)
    started_monotonic = monotonic()
    evidence.state("RUNNING", started_utc)
    initial_counts: dict[str, int] = {}
    final_counts: dict[str, int] = {}
    completed = False
    administrative_stop = False
    with (
        ownership,
        ObservatoryStore.open_collector(
            config.database_path,
            ownership.fence,
            clock=clock,  # type: ignore[arg-type]
        ) as store,
        OwnershipSupervisor(ownership, interval_seconds=config.heartbeat_seconds) as supervisor,
    ):
        service._ownership_supervisor = supervisor
        initial_counts = _counts(store)
        initial_snapshot = build_intelligence_snapshot(
            store, valid_as_of=started_utc, known_at=started_utc, generated_at=started_utc
        )["deterministic_fingerprint"]
        next_cycle = started_monotonic
        next_sample = started_monotonic
        next_checkpoint = started_monotonic
        while True:
            supervisor.renew_if_due()
            current_monotonic = monotonic()
            elapsed = max(0.0, current_monotonic - started_monotonic)
            if elapsed >= plan.duration_seconds:
                completed = True
                break
            if config.stop_path.exists():
                administrative_stop = True
                break
            if current_monotonic >= next_cycle:
                cycle = service.run_once(store, as_of=clock())
                evidence.cycles.append(cycle)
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
            if current_monotonic >= next_sample:
                sampled_at = clock()
                metrics = resource_metrics(config, store=store)
                evidence.resources.append(
                    {
                        "sampled_at": iso(sampled_at),
                        "elapsed_seconds": round(elapsed, 6),
                        **metrics,
                    }
                )
                health = classify_operational_health(
                    store, now=sampled_at, heartbeat_stale_seconds=max(120, int(plan.poll_seconds * 2))
                )
                alerts = evaluate_operational_health(
                    store,
                    now=sampled_at,
                    database_path=config.database_path,
                    cursor_stale_seconds=28_800,
                )
                persist_alerts(store, alerts)
                evidence.health.append(
                    {
                        "sampled_at": iso(sampled_at),
                        "elapsed_seconds": round(elapsed, 6),
                        "status": health["status"],
                        "alert_count": len(alerts),
                    }
                )
                next_sample += plan.sample_seconds
            if current_monotonic >= next_checkpoint:
                evidence.summary = {
                    "status": "RUNNING",
                    "actual_elapsed_seconds": round(elapsed, 6),
                    "initial_counts": initial_counts,
                    "current_counts": _counts(store),
                }
                evidence.checkpoint()
                next_checkpoint += plan.checkpoint_seconds
            nearest = min(
                started_monotonic + plan.duration_seconds,
                next_cycle,
                next_sample,
                next_checkpoint,
            )
            sleeper(max(0.0, min(0.5, nearest - monotonic())))
        stop_requested_at = clock()
        evidence.state("STOP_REQUESTED", stop_requested_at)
        store.heartbeat(
            service_id=service.service_id,
            process_id=os.getpid(),
            started_at=service.started_at,
            heartbeat_at=stop_requested_at,
            state="STOP_REQUESTED",
            metrics=resource_metrics(config, store=store),
        )
        evidence.state("FINAL_CHECKPOINT", clock())
        store.heartbeat(
            service_id=service.service_id,
            process_id=os.getpid(),
            started_at=service.started_at,
            heartbeat_at=clock(),
            state="FINAL_CHECKPOINT",
            metrics=resource_metrics(config, store=store),
        )
        finished_utc = clock().astimezone(UTC)
        actual_elapsed = max(0.0, monotonic() - started_monotonic)
        final_counts = _counts(store)
        final_snapshot = build_intelligence_snapshot(
            store, valid_as_of=finished_utc, known_at=finished_utc, generated_at=finished_utc
        )["deterministic_fingerprint"]
        store.heartbeat(
            service_id=service.service_id,
            process_id=os.getpid(),
            started_at=service.started_at,
            heartbeat_at=finished_utc,
            state="STOPPED",
            metrics=resource_metrics(config, store=store),
        )
        evidence.state("STOPPED", finished_utc)
        evidence.source_coverage(_source_coverage(store, started_utc))
        duplicate_count = int(
            store.connection.execute(
                "SELECT COALESCE(SUM(duplicate_count),0) FROM collection_runs WHERE started_at>=?",
                (iso(started_utc),),
            ).fetchone()[0]
        )
        failure_count = int(
            store.connection.execute(
                "SELECT COALESCE(SUM(failure_count),0) FROM collection_runs WHERE started_at>=?",
                (iso(started_utc),),
            ).fetchone()[0]
        )
        request_count = final_counts["provider_requests"] - initial_counts["provider_requests"]
        missing_providers = sorted(set(plan.expected_provider_ids) - set(provider_ids))
        if plan.duration_seconds == 14_400 and completed and not missing_providers and not failure_count:
            classification = "FOUR_HOUR_SUPERVISED_ENDURANCE_PASS"
        elif actual_elapsed > 0:
            classification = "FOUR_HOUR_SUPERVISED_ENDURANCE_PARTIAL"
        else:
            classification = "FOUR_HOUR_TEST_NOT_COMPLETED"
        evidence.summary = {
            "classification": classification,
            "run_id": plan.run_id,
            "started_at": iso(started_utc),
            "finished_at": iso(finished_utc),
            "planned_duration_seconds": plan.duration_seconds,
            "actual_elapsed_seconds": round(actual_elapsed, 6),
            "full_duration_completed": completed,
            "administrative_stop": administrative_stop,
            "configured_provider_ids": list(provider_ids),
            "missing_provider_ids": missing_providers,
            "collection_cycles": len(evidence.cycles),
            "duplicate_records_rejected": duplicate_count,
            "provider_failures": failure_count,
            "provider_requests": request_count,
            "initial_counts": initial_counts,
            "final_counts": final_counts,
            "initial_snapshot_fingerprint": initial_snapshot,
            "final_snapshot_fingerprint": final_snapshot,
            "sqlite_integrity": store.integrity_check(),
            "resource_summary": _resource_summary(evidence.resources),
        }
        evidence.checkpoint()
        supervisor.assert_healthy()
    service._ownership_supervisor = None
    return evidence.summary


__all__ = [
    "BOUNDED_AUTHORIZATION",
    "QUALIFIED_PROVIDER_IDS",
    "SOAK_AUTHORIZATION",
    "EndurancePlan",
    "FaultInjectingProvider",
    "run_bounded_endurance",
]
