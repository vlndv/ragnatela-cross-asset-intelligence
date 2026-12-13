from __future__ import annotations

import json
import os
from contextlib import ExitStack
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path
from wsgiref.simple_server import make_server

import pytest

from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import ActiveOwnershipError, CollectorOwnership
from ragnatela.scoped_resources import ExclusiveWSGIServer, ResourceUnavailable, reserve_evidence_root

CONTEXT = get_context("spawn")
NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def owner(database: Path) -> CollectorOwnership:
    return CollectorOwnership(database, database.parent / "owner.lease", stale_seconds=120, clock=lambda: NOW)


def take_result(connection):
    assert connection.poll(20), "child did not reach the expected barrier"
    return connection.recv()


def bind(port=0):
    return make_server("127.0.0.1", port, lambda *_: [], server_class=ExclusiveWSGIServer)


def _compete(database: Path, evidence: Path | None, run_id: str, conn, start, release):
    conn.send(os.getpid())
    if not start.wait(20):
        raise TimeoutError("start barrier")
    try:
        with owner(database) as lease, ExitStack() as resources:
            assert lease.fence is not None
            if evidence is not None:
                resources.enter_context(reserve_evidence_root(evidence))
            with ObservatoryStore.open_collector(database, lease.fence, clock=lease.clock) as store:
                store.begin_run(run_id, "SYNTHETIC", NOW)
                store.set_cursor("SYNTH", "M5", run_id, NOW)
            conn.send((os.getpid(), "WON", lease.fence.generation, run_id))
            if not release.wait(20):
                raise TimeoutError("release barrier")
    except (ActiveOwnershipError, ResourceUnavailable) as exc:
        conn.send((os.getpid(), type(exc).__name__, None, run_id))


@pytest.mark.parametrize("different_state", [False, True])
def test_independent_simultaneous_requests_have_one_resource_winner(
    tmp_path, different_state, record_property
):
    evidence = tmp_path / "shared-evidence" if different_state else None
    first = tmp_path / "first" / "state.sqlite3"
    (first.parent / "nested").mkdir(parents=True)
    second = (
        tmp_path / "second" / "state.sqlite3"
        if different_state
        else first.parent / "nested" / ".." / first.name
    )
    start, release = CONTEXT.Event(), CONTEXT.Event()
    children = []
    try:
        for index, database in enumerate((first, second)):
            recv, send = CONTEXT.Pipe()
            process = CONTEXT.Process(
                target=_compete,
                args=(database, evidence, f"synthetic-{index}", send, start, release),
            )
            process.start()
            send.close()
            children.append((process, recv))
        actual = {take_result(conn) for _, conn in children}
        assert len(actual) == 2
        start.set()
        outcomes = [take_result(conn) for _, conn in children]
        expected_loser = "ResourceUnavailable" if different_state else "ActiveOwnershipError"
        assert {result[1] for result in outcomes} == {expected_loser, "WON"}
        winner = next(result for result in outcomes if result[1] == "WON")
        assert winner[2] == 1
        won_path = (first, second)[int(winner[3].split("-")[-1])]
        with ObservatoryStore.open_read_only(won_path) as store:
            assert store.get_cursor("SYNTH", "M5") == winner[3]
            assert store.integrity_check() == "ok"
        record_property("process_outcomes", json.dumps(outcomes))
    finally:
        start.set()
        release.set()
        for process, conn in children:
            process.join(25)
            conn.close()
            assert process.exitcode == 0


def _offline_writer(database: Path, conn, collector_active):
    with ObservatoryStore(database) as store:
        conn.send(os.getpid())
        if not collector_active.wait(20):
            raise TimeoutError("ownership barrier")
        try:
            store.set_cursor("SYNTH", "M5", "offline-overwrite", NOW)
        except PermissionError as exc:
            conn.send(type(exc).__name__)
        else:
            conn.send("UNSAFE_WRITE")


def test_independent_already_open_offline_writer_is_fenced(tmp_path, record_property):
    path = tmp_path / "state.sqlite3"
    active = CONTEXT.Event()
    recv, send = CONTEXT.Pipe()
    process = CONTEXT.Process(target=_offline_writer, args=(path, send, active))
    process.start()
    send.close()
    try:
        offline_pid = take_result(recv)
        assert offline_pid != os.getpid()
        with owner(path) as lease:
            assert lease.fence is not None
            active.set()
            assert take_result(recv) == "PermissionError"
            with ObservatoryStore.open_collector(path, lease.fence, clock=lease.clock) as store:
                assert store.get_cursor("SYNTH", "M5") is None
            record_property(
                "process_outcomes", f"offline={offline_pid}, collector={os.getpid()}, generation=1"
            )
    finally:
        active.set()
        process.join(25)
        recv.close()
        assert process.exitcode == 0


def _hold_until_crash(evidence, recv):
    with reserve_evidence_root(evidence):
        recv.send(os.getpid())
        if not recv.poll(20):
            raise TimeoutError("crash barrier")
        recv.recv()
        os._exit(83)


def test_abandoned_guard_releases_at_process_exit_and_old_close_is_idempotent(tmp_path, record_property):
    evidence = tmp_path / "evidence"
    parent, child = CONTEXT.Pipe()
    previous = CONTEXT.Process(target=_hold_until_crash, args=(evidence, child))
    previous.start()
    child.close()
    with parent:
        pid = take_result(parent)
        with pytest.raises(ResourceUnavailable), reserve_evidence_root(evidence):
            pytest.fail("abandoned guard recovered before predecessor exited")
        parent.send(True)
        previous.join(25)
        assert previous.exitcode == 83
    former_scope = ExitStack()
    former_scope.enter_context(reserve_evidence_root(evidence))
    former_scope.close()
    with reserve_evidence_root(evidence):
        former_scope.close()
        with pytest.raises(ResourceUnavailable), reserve_evidence_root(evidence):
            pytest.fail("former scope released its successor")
        assert not evidence.exists()
    record_property("process_outcomes", f"crashed={pid}, successor={os.getpid()}, exit=83")


def _try_occupied_port(database: Path, evidence: Path, port: int, conn):
    with owner(database) as lease:
        assert lease.fence is not None
        try:
            with reserve_evidence_root(evidence), bind(port):
                conn.send((os.getpid(), "UNSAFE_DOUBLE_BIND", lease.fence.generation))
        except OSError as exc:
            with reserve_evidence_root(evidence):
                conn.send(
                    (os.getpid(), exc.winerror if os.name == "nt" else exc.errno, lease.fence.generation)
                )


def test_independent_listener_collision_rolls_back_partial_reservation(tmp_path, record_property):
    path = tmp_path / "first" / "state.sqlite3"
    evidence = tmp_path / "evidence"
    recv, send = CONTEXT.Pipe()
    with owner(path), bind() as listener:
        process = CONTEXT.Process(
            target=_try_occupied_port,
            args=(tmp_path / "second" / "state.sqlite3", evidence, listener.server_port, send),
        )
        process.start()
        send.close()
        with recv:
            other_id, error, generation = take_result(recv)
        process.join(25)
        assert process.exitcode == 0 and other_id != os.getpid()
        assert error in {98, 48, 10013, 10048} and generation == 1
        assert not evidence.exists()
        record_property("process_outcomes", f"holder={os.getpid()}, contender={other_id}, bind_error={error}")


def test_resource_permission_error_fails_closed_before_admission(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"

    def denied(*_args, **_kwargs):
        raise PermissionError("synthetic ordinary-user denial")

    with monkeypatch.context() as scoped:
        scoped.setattr(os, "open", denied)
        with pytest.raises(ResourceUnavailable), reserve_evidence_root(evidence):
            pytest.fail("permission denial admitted evidence mutation")
    assert not evidence.exists()
