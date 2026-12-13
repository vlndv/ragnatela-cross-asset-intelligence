from __future__ import annotations

import json
import multiprocessing
import os
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_contracts import (
    DataQuality,
    GraphNode,
    MarketStatus,
    ObservationRecord,
)
from ragnatela.observatory_service import CollectorService, request_graceful_stop
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import (
    ActiveOwnershipError,
    CollectorOwnership,
    OwnershipLostError,
    OwnershipSupervisor,
)

T0 = datetime(2026, 12, 6, 12, tzinfo=UTC)


def _observation(moment: datetime, *, run_id: str = "R6_2_TEST") -> ObservationRecord:
    return ObservationRecord(
        instrument="XAUUSD",
        source="R6_2_SYNTHETIC_FIXTURE",
        source_symbol="XAU_USD",
        source_timestamp=moment,
        receipt_timestamp=moment,
        first_available_timestamp=moment,
        timeframe="M5",
        price_basis="CLOSE",
        value=Decimal(2000),
        unit="USD",
        currency="USD",
        market_status=MarketStatus.OPEN,
        freshness_seconds=0,
        quality=DataQuality.QUALIFIED,
        collection_run_id=run_id,
    )


def _contender(
    database: str,
    lease: str,
    start: multiprocessing.synchronize.Event,
    release: multiprocessing.synchronize.Event,
    results: multiprocessing.queues.Queue,
    stale_seconds: float,
) -> None:
    ownership = CollectorOwnership(Path(database), Path(lease), stale_seconds=stale_seconds, timeout=10)
    start.wait(10)
    try:
        fence = ownership.acquire()
    except ActiveOwnershipError:
        results.put(("REJECTED", os.getpid(), None))
        return
    results.put(("ACQUIRED", os.getpid(), fence.generation))
    release.wait(10)
    ownership.release()


def _realtime_owner(
    database: str,
    lease: str,
    commands: multiprocessing.queues.Queue,
    results: multiprocessing.queues.Queue,
) -> None:
    ownership = CollectorOwnership(Path(database), Path(lease), stale_seconds=120, timeout=30)
    with (
        ownership,
        ObservatoryStore.open_collector(
            Path(database),
            ownership.fence,  # type: ignore[arg-type]
        ) as store,
        OwnershipSupervisor(ownership, interval_seconds=5) as supervisor,
    ):
        results.put(("READY", ownership.fence.generation, os.getpid()))  # type: ignore[union-attr]
        command = commands.get(timeout=150)
        if command == "WRITE":
            supervisor.assert_healthy()
            store.set_cursor("R6_2_FIXTURE", "DEFAULT", "AFTER_120_SECONDS", datetime.now(UTC))
            results.put(("WRITE_OK", ownership.fence.generation, os.getpid()))  # type: ignore[union-attr]
            command = commands.get(timeout=20)
        if command != "STOP":
            raise RuntimeError(f"unexpected real-time owner command: {command}")


def _unsupervised_owner(
    database: str,
    lease: str,
    commands: multiprocessing.queues.Queue,
    results: multiprocessing.queues.Queue,
    stale_seconds: float,
) -> None:
    owner = CollectorOwnership(Path(database), Path(lease), stale_seconds=stale_seconds, timeout=10)
    fence = owner.acquire()
    store = ObservatoryStore.open_collector(Path(database), fence)
    results.put(("READY", fence.generation, os.getpid()))
    command = commands.get(timeout=20)
    if command == "WRITE":
        try:
            store.set_cursor("R6_2_FIXTURE", "DEFAULT", "STALE_PROCESS_WRITE", datetime.now(UTC))
        except OwnershipLostError:
            results.put(("WRITE_REJECTED", fence.generation, os.getpid()))
        else:
            results.put(("WRITE_ADMITTED", fence.generation, os.getpid()))
    results.put(("RELEASED", owner.release(), os.getpid()))
    store.close()


def _owner_killed_in_transaction(
    database: str,
    lease: str,
    ready: multiprocessing.synchronize.Event,
    stale_seconds: float,
) -> None:
    owner = CollectorOwnership(Path(database), Path(lease), stale_seconds=stale_seconds, timeout=10)
    fence = owner.acquire()
    with (
        ObservatoryStore.open_collector(Path(database), fence) as store,
        store.transaction() as connection,
    ):
        connection.execute(
            "INSERT INTO collection_runs(run_id,provider,started_at,status) "
            "VALUES('UNCOMMITTED','R6_2_FIXTURE',?,'RUNNING')",
            (datetime.now(UTC).isoformat(),),
        )
        ready.set()
        while True:
            time.sleep(1)


def test_simultaneous_independent_process_acquisition_has_one_winner(tmp_path: Path) -> None:
    context = multiprocessing.get_context("spawn")
    start = context.Event()
    release = context.Event()
    results = context.Queue()
    database = tmp_path / "contended.sqlite3"
    lease = tmp_path / "collector.lease.json"
    contenders = [
        context.Process(
            target=_contender,
            args=(str(database), str(lease), start, release, results, 120.0),
        )
        for _ in range(2)
    ]
    for process in contenders:
        process.start()
    start.set()
    outcomes = [results.get(timeout=20) for _ in contenders]
    release.set()
    for process in contenders:
        process.join(20)
        assert process.exitcode == 0
    assert [row[0] for row in outcomes].count("ACQUIRED") == 1
    assert [row[0] for row in outcomes].count("REJECTED") == 1
    assert {row[2] for row in outcomes if row[0] == "ACQUIRED"} == {1}
    with ObservatoryStore.open_read_only(database) as store:
        assert store.integrity_check() == "ok"


def test_takeover_advances_generation_and_fences_every_storage_write(tmp_path: Path) -> None:
    database = tmp_path / "state.sqlite3"
    lease = tmp_path / "collector.lease.json"
    clock_a = [T0]
    owner_a = CollectorOwnership(database, lease, stale_seconds=2, clock=lambda: clock_a[0])
    fence_a = owner_a.acquire()
    store_a = ObservatoryStore.open_collector(database, fence_a, clock=lambda: clock_a[0])
    store_a.insert_observation(_observation(T0))
    store_a.set_cursor("R6_2_FIXTURE", "DEFAULT", "A", T0)

    clock_b = [T0 + timedelta(seconds=3)]
    owner_b = CollectorOwnership(database, lease, stale_seconds=2, clock=lambda: clock_b[0])
    fence_b = owner_b.acquire()
    assert fence_b.generation == fence_a.generation + 1
    mirror_before = lease.read_bytes()

    stale_mutations = (
        lambda: store_a.insert_observation(_observation(T0 + timedelta(seconds=1))),
        lambda: store_a.set_cursor("R6_2_FIXTURE", "DEFAULT", "STALE", clock_b[0]),
        lambda: store_a.append_node(
            GraphNode(
                node_type="ASSET",
                natural_key="STALE",
                label="STALE",
                valid_from=clock_b[0],
                recorded_at=clock_b[0],
                attributes={},
            )
        ),
        lambda: store_a.heartbeat(
            service_id="RAGNATELA_COLLECTOR",
            process_id=os.getpid(),
            started_at=T0,
            heartbeat_at=clock_b[0],
            state="RUNNING",
            metrics={},
        ),
    )
    for mutation in stale_mutations:
        with pytest.raises(OwnershipLostError):
            mutation()
    assert owner_a.release() is False
    assert lease.read_bytes() == mirror_before

    with ObservatoryStore.open_collector(database, fence_b, clock=lambda: clock_b[0]) as store_b:
        store_b.set_cursor("R6_2_FIXTURE", "DEFAULT", "B", clock_b[0])
        assert store_b.get_cursor("R6_2_FIXTURE") == "B"
        assert len(store_b.observations()) == 1
    store_a.close()
    assert owner_b.release() is True


def test_offline_writer_and_restore_cannot_bypass_active_owner(tmp_path: Path) -> None:
    database = tmp_path / "active.sqlite3"
    lease = tmp_path / "collector.lease.json"
    owner = CollectorOwnership(database, lease, stale_seconds=120)
    fence = owner.acquire()
    with ObservatoryStore.open_collector(database, fence) as store:
        backup = store.backup(tmp_path / "backup.sqlite3")
        with pytest.raises(PermissionError, match="offline writer rejected"):
            ObservatoryStore(database)
        with pytest.raises(PermissionError, match="requires a new database identity"):
            ObservatoryStore.restore(backup=backup, destination=database)
    owner.release()
    with ObservatoryStore(database) as offline:
        assert offline.integrity_check() == "ok"


def test_heartbeat_failure_latches_and_does_not_reacquire(tmp_path: Path) -> None:
    database = tmp_path / "heartbeat.sqlite3"
    lease = tmp_path / "collector.lease.json"
    owner = CollectorOwnership(database, lease, stale_seconds=2)
    fence = owner.acquire()
    original_heartbeat = owner.heartbeat
    failures = [False]

    def injected_failure() -> None:
        if failures[0]:
            raise OSError("R6_2_INJECTED_HEARTBEAT_FAILURE")
        original_heartbeat()

    owner.heartbeat = injected_failure  # type: ignore[method-assign]
    supervisor = OwnershipSupervisor(owner, interval_seconds=0.05)
    supervisor.start()
    failures[0] = True
    deadline = time.monotonic() + 2
    while supervisor.error is None and time.monotonic() < deadline:
        time.sleep(0.01)
    with pytest.raises(OwnershipLostError):
        supervisor.assert_healthy()
    supervisor.stop()
    assert owner.fence == fence
    assert owner.release() is True


def test_live_but_stale_process_is_fenced_after_atomic_takeover(tmp_path: Path) -> None:
    context = multiprocessing.get_context("spawn")
    commands = context.Queue()
    results = context.Queue()
    database = tmp_path / "live-stale.sqlite3"
    lease = tmp_path / "collector.lease.json"
    old_process = context.Process(
        target=_unsupervised_owner,
        args=(str(database), str(lease), commands, results, 0.2),
    )
    old_process.start()
    assert results.get(timeout=20)[0] == "READY"
    time.sleep(0.3)
    # The predecessor still expires at 0.2 s. Give the unsupervised successor
    # time to wait for the predecessor's replies and for Windows process exit.
    successor = CollectorOwnership(database, lease, stale_seconds=120)
    successor_fence = successor.acquire()
    assert successor_fence.generation == 2
    commands.put("WRITE")
    assert results.get(timeout=20)[0] == "WRITE_REJECTED"
    released = results.get(timeout=20)
    assert released[:2] == ("RELEASED", False)
    old_process.join(20)
    assert old_process.exitcode == 0
    with ObservatoryStore.open_collector(database, successor_fence) as store:
        assert store.get_cursor("R6_2_FIXTURE") is None
        assert store.integrity_check() == "ok"
    assert successor.release() is True


def test_killed_database_transaction_rolls_back_and_recovers(tmp_path: Path) -> None:
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    database = tmp_path / "killed-write.sqlite3"
    lease = tmp_path / "collector.lease.json"
    process = context.Process(
        target=_owner_killed_in_transaction,
        args=(str(database), str(lease), ready, 0.2),
    )
    process.start()
    assert ready.wait(20)
    process.kill()
    process.join(20)
    assert process.exitcode != 0
    with ObservatoryStore.open_read_only(database) as store:
        status = store.service_status()
        assert status["effective_state"] == "CRASHED"
        assert (
            store.connection.execute(
                "SELECT COUNT(*) FROM collection_runs WHERE run_id='UNCOMMITTED'"
            ).fetchone()[0]
            == 0
        )
        assert store.integrity_check() == "ok"
    time.sleep(0.3)
    recovered = CollectorOwnership(database, lease, stale_seconds=0.2)
    fence = recovered.acquire()
    assert fence.generation == 2
    with ObservatoryStore.open_collector(database, fence) as store:
        store.set_cursor("R6_2_FIXTURE", "DEFAULT", "RECOVERED", datetime.now(UTC))
        assert store.get_cursor("R6_2_FIXTURE") == "RECOVERED"
    recovered.release()


def test_clean_collector_stop_persists_stopped_before_release(tmp_path: Path) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path / "state",
        poll_seconds=0.05,
        heartbeat_seconds=0.02,
        lease_stale_seconds=2,
    )
    service = CollectorService(config, ())
    import threading

    thread = threading.Thread(target=service.run_forever, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not config.lease_path.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert config.lease_path.exists()
    request_graceful_stop(config)
    thread.join(5)
    assert not thread.is_alive()
    assert not config.lease_path.exists()
    with ObservatoryStore.open_read_only(config.database_path) as store:
        status = store.service_status()
        assert status["state"] == "STOPPED"
        assert status["ownership"]["state"] == "RELEASED"
        assert status["effective_state"] == "STOPPED"


@pytest.mark.skipif(
    os.environ.get("RAGNATELA_R6_2_REALTIME_STALE_TEST") != "1",
    reason="run explicitly for the real independent-process 120-second qualification",
)
def test_live_owner_remains_exclusive_beyond_actual_120_second_boundary(tmp_path: Path) -> None:
    context = multiprocessing.get_context("spawn")
    commands = context.Queue()
    results = context.Queue()
    database = tmp_path / "live-120.sqlite3"
    lease = tmp_path / "collector.lease.json"
    owner = context.Process(
        target=_realtime_owner,
        args=(str(database), str(lease), commands, results),
    )
    owner.start()
    ready = results.get(timeout=20)
    assert ready[0] == "READY"
    started = datetime.now(UTC)
    time.sleep(121.0)

    start = context.Event()
    release = context.Event()
    contender_results = context.Queue()
    contender = context.Process(
        target=_contender,
        args=(str(database), str(lease), start, release, contender_results, 120.0),
    )
    contender.start()
    start.set()
    contender_outcome = contender_results.get(timeout=20)
    assert contender_outcome[0] == "REJECTED"
    release.set()
    contender.join(20)
    assert contender.exitcode == 0

    commands.put("WRITE")
    assert results.get(timeout=20)[0] == "WRITE_OK"
    commands.put("STOP")
    owner.join(20)
    finished = datetime.now(UTC)
    assert owner.exitcode == 0
    assert (finished - started).total_seconds() >= 120
    with ObservatoryStore.open_read_only(database) as store:
        assert store.get_cursor("R6_2_FIXTURE") == "AFTER_120_SECONDS"
        assert store.integrity_check() == "ok"
    print(
        json.dumps(
            {
                "schema": "RAGNATELA_R6_2_LIVE_OWNER_120_SECOND_TEST_V1",
                "started_at": started.isoformat().replace("+00:00", "Z"),
                "finished_at": finished.isoformat().replace("+00:00", "Z"),
                "actual_elapsed_seconds": round((finished - started).total_seconds(), 6),
                "owner_process_id": ready[2],
                "owner_generation": ready[1],
                "contender_process_id": contender_outcome[1],
                "contender_result": contender_outcome[0],
                "post_boundary_write": "WRITE_OK",
                "sqlite_integrity": "ok",
            },
            sort_keys=True,
        )
    )
