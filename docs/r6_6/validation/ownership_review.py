"""Offline review of frozen V7. All writers and sockets use synthetic fixtures."""

from __future__ import annotations

import argparse
import ctypes
import json
import multiprocessing as mp
import os
import platform
import socket
import sqlite3
import subprocess
import sys
from contextlib import closing
from ctypes import wintypes
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import ActiveOwnershipError, CollectorOwnership, OwnershipLostError
from ragnatela.process_conflicts import ProcessClassification, _sqlite_assessment
from ragnatela.process_conflicts_v4 import RuntimeIdentity
from ragnatela.process_conflicts_v5 import classify_conflicts_v5
from ragnatela.windows_process_discovery import DiscoveryError, discover_windows_v5

if TYPE_CHECKING:
    from multiprocessing.connection import Connection
    from multiprocessing.synchronize import Event

START = datetime(2030, 1, 1, tzinfo=UTC)
EXPIRED = START + timedelta(seconds=121)
DB = "ragnatela.sqlite3"
LEASE = "collector.lease.json"
PROVIDER = "SYNTHETIC"
STREAM = "XAU"
CONTEXT = mp.get_context("spawn")


def owner(root: Path, moment: datetime, *, path: Path | None = None) -> CollectorOwnership:
    return CollectorOwnership(
        root / DB if path is None else path, root / LEASE, stale_seconds=120, clock=lambda: moment, timeout=5
    )


def read(conn: Connection) -> dict:
    if not conn.poll(25):
        raise TimeoutError("synthetic child did not report")
    return conn.recv()


def finish(process: mp.Process, expected: int = 0) -> None:
    process.join(25)
    if process.exitcode != expected:
        raise RuntimeError(f"synthetic child exit {process.exitcode}, expected {expected}")


def expect(error: type[Exception], action) -> str:
    try:
        action()
    except error as exc:
        return type(exc).__name__
    raise AssertionError(f"expected {error.__name__}")


def inspect_db(root: Path) -> dict:
    with ObservatoryStore.open_read_only(root / DB) as store:
        return {
            "integrity": store.connection.execute("PRAGMA integrity_check").fetchone()[0],
            "cursor": store.get_cursor(PROVIDER, STREAM),
            "runs": store.connection.execute("SELECT COUNT(*) FROM collection_runs").fetchone()[0],
        }


def acquisition_worker(
    root: Path, db: Path, run_id: str, conn: Connection, begin: Event, release: Event
) -> None:
    lease = owner(root, START, path=db)
    conn.send({"pid": os.getpid()})
    if not begin.wait(25):
        raise TimeoutError("acquisition barrier")
    try:
        fence = lease.acquire()
    except ActiveOwnershipError:
        conn.send({"pid": os.getpid(), "run_id": run_id, "outcome": "ACTIVE_REJECTED"})
        return
    with ObservatoryStore.open_collector(db, fence, clock=lambda: START) as store:
        store.begin_run(run_id, PROVIDER, START)
        store.set_cursor(PROVIDER, STREAM, run_id, START)
    conn.send({"pid": os.getpid(), "run_id": run_id, "outcome": "ACQUIRED", "generation": fence.generation})
    if not release.wait(25):
        raise TimeoutError("acquisition release barrier")
    conn.send({"released": lease.release()})


def concurrent_acquisition(root: Path) -> dict:
    root.mkdir()
    (root / "nested").mkdir()
    start, release = CONTEXT.Event(), CONTEXT.Event()
    children = []
    for db, run_id in ((root / DB, "synthetic-A"), (root / "nested" / ".." / DB, "synthetic-B")):
        parent, child = CONTEXT.Pipe()
        process = CONTEXT.Process(target=acquisition_worker, args=(root, db, run_id, child, start, release))
        process.start()
        child.close()
        children.append((process, parent))
    try:
        assert len({read(parent)["pid"] for _, parent in children}) == 2
        start.set()
        outcomes = [read(parent) for _, parent in children]
        assert sorted(item["outcome"] for item in outcomes) == ["ACQUIRED", "ACTIVE_REJECTED"]
        winner = next(item for item in outcomes if item["outcome"] == "ACQUIRED")
        release.set()
        for process, parent in children:
            if process.pid == winner["pid"]:
                assert read(parent) == {"released": True}
            finish(process)
        result = inspect_db(root)
        assert result == {"integrity": "ok", "cursor": winner["run_id"], "runs": 1}
        assert winner["generation"] == 1
        return {"children": outcomes, "database": result, "alias": "lexical-parent-segment"}
    finally:
        start.set()
        release.set()
        for _, parent in children:
            parent.close()


def paused_worker(root: Path, conn: Connection) -> None:
    moment = START
    lease = CollectorOwnership(root / DB, root / LEASE, stale_seconds=120, clock=lambda: moment)
    fence = lease.acquire()
    with ObservatoryStore.open_collector(root / DB, fence, clock=lambda: moment) as store:
        store.begin_run("synthetic-original", PROVIDER, START)
        store.set_cursor(PROVIDER, STREAM, "original", START)
        conn.send({"pid": os.getpid(), "generation": fence.generation})
        if not conn.poll(25):
            raise TimeoutError("takeover barrier")
        conn.recv()
        moment = EXPIRED
        rejection = expect(OwnershipLostError, lambda: store.set_cursor(PROVIDER, STREAM, "stale", moment))
        heartbeat = expect(OwnershipLostError, lease.heartbeat)
        with ObservatoryStore.open_collector(root / DB, fence, clock=lambda: moment) as reopened:
            bootstrap_changes = reopened.connection.total_changes
            reopen_rejection = expect(
                OwnershipLostError, lambda: reopened.set_cursor(PROVIDER, STREAM, "stale", moment)
            )
        conn.send(
            {
                "post_takeover_write": rejection,
                "post_takeover_heartbeat": heartbeat,
                "stale_reopen_bootstrap_changes": bootstrap_changes,
                "stale_reopen_operational_write": reopen_rejection,
                "stale_release": lease.release(),
            }
        )


def paused_takeover(root: Path) -> dict:
    parent, child = CONTEXT.Pipe()
    process = CONTEXT.Process(target=paused_worker, args=(root, child))
    process.start()
    child.close()
    with parent:
        original = read(parent)
        with closing(sqlite3.connect(root / DB, timeout=5)) as observer:
            assert original["pid"] != os.getpid()
            successor = owner(root, EXPIRED)
            fence = successor.acquire()
            assert (original["generation"], fence.generation) == (1, 2)
            with ObservatoryStore.open_collector(root / DB, fence, clock=lambda: EXPIRED) as store:
                store.set_cursor(PROVIDER, STREAM, "successor", EXPIRED)
                before = observer.execute("PRAGMA data_version").fetchone()[0]
                parent.send(True)
                observed = read(parent)
                after = observer.execute("PRAGMA data_version").fetchone()[0]
                assert observed["stale_reopen_bootstrap_changes"] > 0 and after != before
                assert observed["stale_release"] is False
                mirror = json.loads((root / LEASE).read_bytes())
                assert mirror["generation"] == 2 and mirror["pid"] == os.getpid()
                assert store.get_cursor(PROVIDER, STREAM) == "successor"
                assert successor.release() is True
        finish(process)
    result = inspect_db(root)
    assert result == {"integrity": "ok", "cursor": "successor", "runs": 1}
    return {
        "original": original,
        "successor_pid": os.getpid(),
        "successor_generation": 2,
        "database": result,
        "bootstrap_changed_committed_database": after != before,
        **observed,
    }


def crash_worker(root: Path, ready: Event, crash: Event) -> None:
    lease = owner(root, START)
    fence = lease.acquire()
    with ObservatoryStore.open_collector(root / DB, fence, clock=lambda: START) as store:
        store.begin_run("synthetic-recover", PROVIDER, START)
        store.set_cursor(PROVIDER, STREAM, "committed", START)
        with store.transaction() as connection:
            connection.execute("UPDATE provider_cursors SET cursor='uncommitted'")
            ready.set()
            if not crash.wait(25):
                raise TimeoutError("crash barrier")
            os._exit(73)


def crash_recovery(root: Path) -> dict:
    ready, crash = CONTEXT.Event(), CONTEXT.Event()
    process = CONTEXT.Process(target=crash_worker, args=(root, ready, crash))
    process.start()
    assert ready.wait(25)
    with ObservatoryStore.open_read_only(root / DB) as reader:
        assert reader.get_cursor(PROVIDER, STREAM) == "committed"
    crash.set()
    finish(process, 73)
    successor = owner(root, EXPIRED)
    with successor:
        fence = successor.fence
        assert fence is not None
        assert fence.generation == 2
        with ObservatoryStore.open_collector(root / DB, fence, clock=lambda: EXPIRED) as store:
            assert store.get_cursor(PROVIDER, STREAM) == "committed"
            duplicate = expect(
                sqlite3.IntegrityError, lambda: store.begin_run("synthetic-recover", PROVIDER, START)
            )
    result = inspect_db(root)
    assert result == {"integrity": "ok", "cursor": "committed", "runs": 1}
    return {
        "crashed_pid": process.pid,
        "exit": process.exitcode,
        "successor_pid": os.getpid(),
        "successor_generation": fence.generation,
        "duplicate_run": duplicate,
        "database": result,
    }


def external_process(root: Path) -> dict:
    args = [sys.executable, "-B", "-c", "import os,sys; print(os.getpid(), flush=True); sys.stdin.read()"]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True) as child:
        assert child.stdout is not None and child.stdin is not None
        actual_pid = int(child.stdout.readline())
        try:
            snapshot = discover_windows_v5()
            rows = [row for row in snapshot.rows if row.process_id == actual_pid]
            observed = classify_conflicts_v5(
                run_id="synthetic-diagnostic",
                state_root=root,
                snapshot=snapshot,
                current_pid=os.getpid(),
                runtime=RuntimeIdentity.current(),
                now=datetime.now(UTC),
            )
            discovery = {
                "attempts": snapshot.attempts,
                "issue_count": len(snapshot.issues),
                "metadata_fields_available": [
                    {
                        "image": bool(row.executable_path),
                        "command_line": bool(row.command_line),
                        "creation_time": row.creation_time is not None,
                    }
                    for row in rows
                ],
                "classifications": [
                    row.classification.value for row in observed if row.process_id == actual_pid
                ],
            }
        except (OSError, DiscoveryError) as exc:
            discovery = {"error_class": type(exc).__name__}
        finally:
            with owner(root, START) as lease:
                assert lease.fence is not None
                generation = lease.fence.generation
            child.stdin.close()
        assert child.wait(timeout=20) == 0
    return {"diagnostic": discovery, "synthetic_pid": actual_pid, "database_generation": generation}


def resource_worker(root: Path, evidence: Path, port: int, conn: Connection) -> None:
    with owner(root, START) as lease:
        fence = lease.fence
        assert fence is not None
        try:
            evidence.mkdir()
        except FileExistsError:
            directory = "ALREADY_RESERVED"
        else:
            directory = "RESERVED"
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(("127.0.0.1", port))
            except OSError as exc:
                bind_error = exc.winerror
            else:
                bind_error = None
        conn.send(
            {
                "pid": os.getpid(),
                "database_generation": fence.generation,
                "evidence_directory": directory,
                "socket_error": bind_error,
            }
        )


def resource_collisions(root: Path) -> dict:
    evidence = root / "shared-evidence"
    evidence.mkdir(parents=True)
    parent, child = CONTEXT.Pipe()
    with owner(root / "first", START) as lease, socket.socket() as listener, parent:
        first = lease.fence
        assert first is not None
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        process = CONTEXT.Process(
            target=resource_worker, args=(root / "second", evidence, listener.getsockname()[1], child)
        )
        process.start()
        child.close()
        observed = read(parent)
        finish(process)
        assert first.generation == observed["database_generation"] == 1
        assert observed["evidence_directory"] == "ALREADY_RESERVED"
        assert observed["socket_error"] in {10013, 10048}
    return {
        "first_pid": os.getpid(),
        "first_database_generation": first.generation,
        "second": observed,
        "loopback_listener_only": True,
    }


def offline_attempt(root: Path, conn: Connection) -> None:
    conn.send({"pid": os.getpid(), "error": expect(PermissionError, lambda: ObservatoryStore(root / DB))})


def offline_writer_race(root: Path) -> dict:
    with ObservatoryStore(root / DB) as offline, owner(root, START) as lease:
        fence = lease.fence
        assert fence is not None
        parent, child = CONTEXT.Pipe()
        process = CONTEXT.Process(target=offline_attempt, args=(root, child))
        process.start()
        child.close()
        with parent:
            blocked_new_open = read(parent)
            finish(process)
        offline.set_cursor(PROVIDER, STREAM, "offline-while-active", START)
        assert offline.get_cursor(PROVIDER, STREAM) == "offline-while-active"
    return {
        "collector_generation": fence.generation,
        "new_offline_open": blocked_new_open,
        "previously_open_offline_writer": "COMMITTED",
    }


def corrupt_worker(root: Path, conn: Connection) -> None:
    # Isolate the frozen connection's failed-open handle until child exit.
    conn.send({"pid": os.getpid(), "error": expect(sqlite3.DatabaseError, owner(root, START).acquire)})


def invalid_authority(root: Path) -> dict:
    root.mkdir()
    invalid, corrupt = root / "invalid", root / "corrupt"
    with owner(invalid, START):
        pass
    with closing(sqlite3.connect(invalid / DB)) as connection, connection:
        connection.execute("UPDATE collector_ownership SET state='SYNTHETIC_INVALID'")
    assessment = _sqlite_assessment(invalid, now=START, process_by_pid={})
    assert assessment is not None and assessment.classification == ProcessClassification.AMBIGUOUS_PROCESS
    with owner(invalid, START) as lease:
        fence = lease.fence
        assert fence is not None
        assert fence.generation == 2
    corrupt.mkdir()
    (corrupt / DB).write_bytes(b"synthetic invalid SQLite fixture")
    corrupt_assessment = _sqlite_assessment(corrupt, now=START, process_by_pid={})
    assert corrupt_assessment is not None
    assert corrupt_assessment.classification == ProcessClassification.AMBIGUOUS_PROCESS
    parent, child = CONTEXT.Pipe()
    process = CONTEXT.Process(target=corrupt_worker, args=(corrupt, child))
    process.start()
    child.close()
    with parent:
        reject_corrupt = read(parent)
        finish(process)
    return {
        "unknown_state_preflight": assessment.classification.value,
        "unknown_state_acquisition": "ACQUIRED",
        "generation": fence.generation,
        "corrupt_preflight": corrupt_assessment.classification.value,
        "corrupt_acquisition": reject_corrupt,
    }


def snapshot_rollback(root: Path) -> dict:
    snapshot = root / "older-synthetic-backup.sqlite3"
    with owner(root, START) as lease:
        first = lease.fence
        assert first is not None
        with ObservatoryStore.open_collector(root / DB, first, clock=lambda: START):
            pass
    with closing(sqlite3.connect(root / DB)) as source, closing(sqlite3.connect(snapshot)) as target:
        source.backup(target)
    with owner(root, START) as lease:
        second = lease.fence
        assert second is not None
    ObservatoryStore.restore(backup=snapshot, destination=root / DB)
    with owner(root, START) as lease:
        after = lease.fence
        assert after is not None
        assert (first.generation, second.generation, after.generation) == (1, 2, 2)
        assert second.owner_token != after.owner_token
    alias = root / "physical-alias.sqlite3"
    os.link(root / DB, alias)
    assert os.path.samefile(root / DB, alias) and (root / DB).resolve() != alias.resolve()
    return {
        "generation_sequence": [1, 2, 2],
        "old_token_reused": False,
        "physical_alias_same_file": True,
        "physical_alias_same_resolved_path": False,
    }


def filesystem(path: Path) -> str:
    volume = ctypes.create_unicode_buffer(260)
    name = ctypes.create_unicode_buffer(260)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetVolumePathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    kernel.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.LPDWORD,
        wintypes.LPDWORD,
        wintypes.LPDWORD,
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    if not kernel.GetVolumePathNameW(str(path), volume, len(volume)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel.GetVolumeInformationW(volume, None, 0, None, None, None, name, len(name)):
        raise ctypes.WinError(ctypes.get_last_error())
    return name.value


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--output", type=Path, required=True)
    output = args.parse_args().output
    if os.name != "nt":
        raise SystemExit("This review requires independent Windows processes.")
    with TemporaryDirectory(prefix="ragnatela-r66-synthetic-") as directory:
        root = Path(directory)
        result = {
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "filesystem": filesystem(root),
            "controller_pid": os.getpid(),
            "simultaneous_same_root": concurrent_acquisition(root / "simultaneous"),
            "paused_takeover": paused_takeover(root / "paused"),
            "crash_recovery": crash_recovery(root / "crash"),
            "external_process": external_process(root / "external"),
            "different_root_resources": resource_collisions(root / "resources"),
            "offline_writer_race": offline_writer_race(root / "offline"),
            "invalid_authority": invalid_authority(root / "invalid"),
            "snapshot_rollback": snapshot_rollback(root / "rollback"),
        }
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Eight synthetic review scenarios recorded on {result['python']}; {result['filesystem']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
