"""Unattended, observer-only collector runtime."""

from __future__ import annotations

import json
import os
import shutil
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterable
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Protocol, Self
from uuid import uuid4

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import NonRetryableCollectionError, iso
from ragnatela.observatory_providers import ObservatoryProvider, validate_batch
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import (
    CollectorOwnership,
    OwnershipLostError,
    OwnershipSupervisor,
)

_PROCESS_MONOTONIC_STARTED = time.monotonic()


def now_utc() -> datetime:
    return datetime.now(UTC)


class ActiveLeaseError(RuntimeError):
    pass


class CycleProcessor(Protocol):
    def process(self, store: ObservatoryStore, *, as_of: datetime) -> dict[str, object]: ...


class ProcessLease:
    """Portable exclusive lease with explicit stale recovery."""

    def __init__(self, path: Path, *, stale_seconds: float, clock: Callable[[], datetime] = now_utc) -> None:
        self.path = Path(path).resolve()
        self.stale_seconds = stale_seconds
        self.clock = clock
        self.token = uuid4().hex
        self.started_at: datetime | None = None
        self.acquired = False

    def _payload(self, heartbeat: datetime) -> dict[str, object]:
        if self.started_at is None:
            raise RuntimeError("legacy process lease has not started")
        return {
            "schema": "RAGNATELA_PROCESS_LEASE_V1",
            "token": self.token,
            "pid": os.getpid(),
            "started_at": iso(self.started_at),
            "heartbeat_at": iso(heartbeat),
        }

    def _write_exclusive(self, data: bytes) -> None:
        descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(descriptor, data)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        now = self.clock()
        self.started_at = now
        data = canonical_json_bytes(self._payload(now))
        try:
            self._write_exclusive(data)
        except FileExistsError:
            try:
                current = json.loads(self.path.read_text(encoding="utf-8"))
                heartbeat = datetime.fromisoformat(current["heartbeat_at"])
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                raise ActiveLeaseError("lease exists but cannot be verified") from exc
            if (now - heartbeat).total_seconds() <= self.stale_seconds:
                raise ActiveLeaseError(f"collector lease is active for pid {current.get('pid', 'UNKNOWN')}")
            stale = self.path.with_name(self.path.name + f".stale.{int(now.timestamp())}")
            try:
                self.path.replace(stale)
                self._write_exclusive(data)
            except OSError as exc:
                raise ActiveLeaseError("stale lease reconciliation failed") from exc
        self.acquired = True

    def heartbeat(self) -> None:
        if not self.acquired:
            raise RuntimeError("lease is not acquired")
        current = json.loads(self.path.read_text(encoding="utf-8"))
        if current.get("token") != self.token:
            raise ActiveLeaseError("lease ownership changed")
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_bytes(canonical_json_bytes(self._payload(self.clock())))
        temporary.replace(self.path)

    def release(self) -> None:
        if not self.acquired:
            return
        try:
            current = json.loads(self.path.read_text(encoding="utf-8"))
            if current.get("token") == self.token:
                self.path.unlink(missing_ok=True)
        finally:
            self.acquired = False

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


@dataclass(slots=True)
class CircuitBreaker:
    failure_threshold: int
    reset_seconds: float
    failures: int = 0
    opened_at: datetime | None = None

    def allow(self, now: datetime) -> bool:
        if self.opened_at is None:
            return True
        if (now - self.opened_at).total_seconds() >= self.reset_seconds:
            self.failures = 0
            self.opened_at = None
            return True
        return False

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self, now: datetime) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = now


def _memory_bytes() -> int | None:
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            process = ctypes.windll.kernel32.GetCurrentProcess()
            query = ctypes.windll.psapi.GetProcessMemoryInfo
            query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            query.restype = wintypes.BOOL
            if query(process, ctypes.byref(counters), counters.cb):
                return int(counters.WorkingSetSize)
            return None
        import resource

        maximum = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(maximum if sys.platform == "darwin" else maximum * 1024)
    except (AttributeError, ImportError, OSError):
        return None


def resource_metrics(
    config: ObservatoryConfig, *, queue_backlog: int = 0, store: ObservatoryStore | None = None
) -> dict[str, object]:
    usage = shutil.disk_usage(config.state_root)
    database_bytes = config.database_path.stat().st_size if config.database_path.exists() else 0
    pending = 0
    failures = 0
    if store is not None:
        pending = int(
            store.connection.execute(
                "SELECT COUNT(*) FROM prospective_outcomes WHERE status='PENDING'"
            ).fetchone()[0]
        )
        failures = int(
            store.connection.execute("SELECT COUNT(*) FROM collection_runs WHERE status='FAILED'").fetchone()[
                0
            ]
        )
    return {
        "process_id": os.getpid(),
        "process_lifetime_seconds": round(time.monotonic() - _PROCESS_MONOTONIC_STARTED, 6),
        "process_cpu_seconds": round(time.process_time(), 6),
        "process_memory_bytes": _memory_bytes(),
        "disk_free_bytes": usage.free,
        "database_bytes": database_bytes,
        "wal_bytes": config.database_path.with_name(config.database_path.name + "-wal").stat().st_size
        if config.database_path.with_name(config.database_path.name + "-wal").exists()
        else 0,
        "queue_backlog": queue_backlog,
        "queue_limit": config.queue_limit,
        "pending_outcomes": pending,
        "failed_collection_runs": failures,
    }


class CollectorService:
    service_id = "RAGNATELA_COLLECTOR"

    def __init__(
        self,
        config: ObservatoryConfig,
        providers: Iterable[ObservatoryProvider],
        *,
        processor: CycleProcessor | None = None,
        clock: Callable[[], datetime] = now_utc,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.providers = tuple(providers)
        self.clock = clock
        self.sleeper = sleeper
        self.processor = processor
        self.started_at = clock()
        self.stop_event = threading.Event()
        self.breakers = {
            provider.provider_id: CircuitBreaker(
                config.circuit_failure_threshold, config.circuit_reset_seconds
            )
            for provider in self.providers
        }
        self.last_collection: dict[str, datetime] = {}
        self._ownership_supervisor: OwnershipSupervisor | None = None

    def _assert_ownership(self) -> None:
        if self._ownership_supervisor is not None:
            self._ownership_supervisor.assert_healthy()

    @staticmethod
    def _persist_request_ledger(
        store: ObservatoryStore, provider: ObservatoryProvider, *, retry_count: int, failed: bool = False
    ) -> None:
        drain = getattr(provider, "drain_request_ledger", None)
        if drain is None:
            return
        for entry in drain():
            request = dict(entry)
            request["retry_count"] = retry_count
            details = dict(request.get("details") or {})
            details["attempt_number"] = retry_count
            request["details"] = details
            if failed and request.get("data_quality") == "PENDING_PARSE":
                request["data_quality"] = "REJECTED_PARSE"
                if request.get("outcome") == "SUCCESS":
                    request["outcome"] = "FAILED_VALIDATION"
            store.record_provider_request(request)

    def request_stop(self) -> None:
        self.stop_event.set()

    def close(self) -> None:
        """Release provider-owned transports without introducing background shutdown work."""
        for provider in self.providers:
            transport = getattr(provider, "transport", None)
            close = getattr(transport, "close", None)
            if callable(close):
                close()

    def _gap_id(self, provider: str, started: datetime, reason: str) -> str:
        return sha256(
            canonical_json_bytes(
                {
                    "provider": provider,
                    "started": iso(started),
                    "reason": reason,
                }
            )
        ).hexdigest()

    def collect_provider(
        self,
        store: ObservatoryStore,
        provider: ObservatoryProvider,
        *,
        as_of: datetime,
        authorize_admission: Callable[[], None] | None = None,
    ) -> dict[str, int | str]:
        breaker = self.breakers[provider.provider_id]
        if not breaker.allow(as_of):
            return {"status": "CIRCUIT_OPEN", "inserted": 0, "duplicates": 0, "failures": 0}
        previous = self.last_collection.get(provider.provider_id) or store.latest_successful_run(
            provider.provider_id
        )
        if previous and (as_of - previous).total_seconds() < provider.minimum_interval_seconds:
            return {"status": "RATE_LIMITED", "inserted": 0, "duplicates": 0, "failures": 0}
        run_id = uuid4().hex
        if authorize_admission is not None:
            authorize_admission()
        store.begin_run(run_id, provider.provider_id, as_of)
        cursor = store.get_cursor(provider.provider_id)
        failure: Exception | None = None
        for attempt in range(self.config.reconnect_attempts + 1):
            self._assert_ownership()
            try:
                begin_attempt = getattr(provider, "begin_collection_attempt", None)
                if callable(begin_attempt):
                    begin_attempt(run_id=run_id, attempt_number=attempt)
                batch = provider.collect(cursor=cursor, as_of=as_of, run_id=run_id)
                self._assert_ownership()
                validation_time = max(as_of, self.clock())
                records = validate_batch(batch, as_of=validation_time)
                self._persist_request_ledger(store, provider, retry_count=attempt)
                inserted = 0
                duplicates = 0
                for record in records:
                    if store.insert_observation(record):
                        inserted += 1
                    else:
                        duplicates += 1
                if batch.next_cursor is not None:
                    store.set_cursor(provider.provider_id, "DEFAULT", batch.next_cursor, as_of)
                if batch.source_status == "AVAILABLE":
                    store.close_open_gaps(provider.provider_id, ended_at=as_of)
                if batch.source_status in {"CLOSED", "UNAVAILABLE"}:
                    reason = batch.gap_reason or batch.source_status
                    store.record_gap(
                        gap_id=self._gap_id(provider.provider_id, as_of, reason),
                        provider=provider.provider_id,
                        instrument=None,
                        started_at=as_of,
                        ended_at=as_of if batch.source_status == "CLOSED" else None,
                        reason=reason,
                        recorded_at=as_of,
                    )
                store.finish_run(
                    run_id,
                    finished_at=self.clock(),
                    status="SUCCESS",
                    inserted=inserted,
                    duplicates=duplicates,
                    failures=0,
                )
                breaker.success()
                self.last_collection[provider.provider_id] = as_of
                return {"status": "SUCCESS", "inserted": inserted, "duplicates": duplicates, "failures": 0}
            except OwnershipLostError:
                raise
            except Exception as exc:  # noqa: BLE001 - provider boundary deliberately contains failures
                self._assert_ownership()
                self._persist_request_ledger(store, provider, retry_count=attempt, failed=True)
                failure = exc
                if isinstance(exc, NonRetryableCollectionError):
                    break
                if attempt < self.config.reconnect_attempts:
                    self.sleeper(self.config.reconnect_base_seconds * (2**attempt))
        if failure is None:
            raise RuntimeError("provider failure boundary returned no error")
        breaker.failure(as_of)
        reason = type(failure).__name__.upper()
        store.record_gap(
            gap_id=self._gap_id(provider.provider_id, as_of, reason),
            provider=provider.provider_id,
            instrument=None,
            started_at=as_of,
            ended_at=None,
            reason=reason,
            recorded_at=self.clock(),
            details={"message": str(failure)[:500]},
        )
        store.finish_run(
            run_id,
            finished_at=self.clock(),
            status="FAILED",
            inserted=0,
            duplicates=0,
            failures=1,
            details={"error": reason},
        )
        result: dict[str, int | str] = {"status": "FAILED", "inserted": 0, "duplicates": 0, "failures": 1}
        if isinstance(failure, NonRetryableCollectionError):
            result["non_retryable_failure"] = type(failure).__name__
        return result

    def run_once(
        self, store: ObservatoryStore, *, as_of: datetime | None = None, heartbeat_state: str = "RUNNING"
    ) -> dict[str, object]:
        moment = self.clock() if as_of is None else as_of.astimezone(UTC)
        results: dict[str, object] = {}
        for provider in self.providers:
            self._assert_ownership()
            results[provider.provider_id] = self.collect_provider(store, provider, as_of=moment)
        self._assert_ownership()
        processing_time = max(moment, self.clock())
        processing = (
            self.processor.process(store, as_of=processing_time) if self.processor else {"status": "DISABLED"}
        )
        store.heartbeat(
            service_id=self.service_id,
            process_id=os.getpid(),
            started_at=self.started_at,
            heartbeat_at=self.clock(),
            state=heartbeat_state,
            metrics=resource_metrics(self.config, store=store),
        )
        return {"as_of": iso(moment), "providers": results, "processing": processing}

    def run_forever(self) -> None:
        self.config.ensure_directories()
        ownership = CollectorOwnership(
            self.config.database_path,
            self.config.lease_path,
            stale_seconds=self.config.lease_stale_seconds,
            clock=self.clock,
            before_activation=lambda: self.config.stop_path.unlink(missing_ok=True),
        )
        previous_handlers: dict[int, object] = {}

        def stop_handler(_signum: int, _frame: object) -> None:
            self.request_stop()

        for code in (signal.SIGINT, signal.SIGTERM):
            try:
                previous_handlers[code] = signal.signal(code, stop_handler)
            except (ValueError, OSError):
                pass
        try:
            with ExitStack() as resources:
                resources.enter_context(ownership)
                if ownership.fence is None:
                    raise RuntimeError("collector ownership acquisition returned no fence")
                store = resources.enter_context(
                    ObservatoryStore.open_collector(
                        self.config.database_path, ownership.fence, clock=self.clock
                    )
                )
                supervisor = resources.enter_context(
                    OwnershipSupervisor(ownership, interval_seconds=self.config.heartbeat_seconds)
                )
                self._ownership_supervisor = supervisor
                store.heartbeat(
                    service_id=self.service_id,
                    process_id=os.getpid(),
                    started_at=self.started_at,
                    heartbeat_at=self.clock(),
                    state="STARTING",
                    metrics=resource_metrics(self.config, store=store),
                )
                while not self.stop_event.is_set():
                    cycle_started = time.monotonic()
                    supervisor.assert_healthy()
                    self.run_once(store)
                    if self.config.stop_path.exists():
                        self.request_stop()
                        break
                    deadline = cycle_started + self.config.poll_seconds
                    next_service_heartbeat = time.monotonic() + self.config.heartbeat_seconds
                    while not self.stop_event.is_set() and time.monotonic() < deadline:
                        supervisor.assert_healthy()
                        if self.config.stop_path.exists():
                            self.request_stop()
                            break
                        now = time.monotonic()
                        wait_for = max(0.0, min(0.5, deadline - now))
                        self.stop_event.wait(wait_for)
                        if not self.stop_event.is_set() and time.monotonic() >= next_service_heartbeat:
                            supervisor.assert_healthy()
                            store.heartbeat(
                                service_id=self.service_id,
                                process_id=os.getpid(),
                                started_at=self.started_at,
                                heartbeat_at=self.clock(),
                                state="RUNNING",
                                metrics=resource_metrics(self.config, store=store),
                            )
                            next_service_heartbeat = time.monotonic() + self.config.heartbeat_seconds
                supervisor.assert_healthy()
                stop_requested = self.clock()
                store.heartbeat(
                    service_id=self.service_id,
                    process_id=os.getpid(),
                    started_at=self.started_at,
                    heartbeat_at=stop_requested,
                    state="STOP_REQUESTED",
                    metrics=resource_metrics(self.config, store=store),
                )
                store.heartbeat(
                    service_id=self.service_id,
                    process_id=os.getpid(),
                    started_at=self.started_at,
                    heartbeat_at=self.clock(),
                    state="FINAL_CHECKPOINT",
                    metrics=resource_metrics(self.config, store=store),
                )
                store.heartbeat(
                    service_id=self.service_id,
                    process_id=os.getpid(),
                    started_at=self.started_at,
                    heartbeat_at=self.clock(),
                    state="STOPPED",
                    metrics=resource_metrics(self.config, store=store),
                )
                supervisor.assert_healthy()
        except OwnershipLostError:
            self.request_stop()
            raise
        finally:
            self._ownership_supervisor = None
            self.close()
            for code, handler in previous_handlers.items():
                signal.signal(code, handler)  # type: ignore[arg-type]


def request_graceful_stop(config: ObservatoryConfig) -> Path:
    config.state_root.mkdir(parents=True, exist_ok=True)
    config.stop_path.write_text("STOP_REQUESTED\n", encoding="utf-8")
    return config.stop_path


__all__ = [
    "ActiveLeaseError",
    "CircuitBreaker",
    "CollectorService",
    "ProcessLease",
    "request_graceful_stop",
    "resource_metrics",
]
