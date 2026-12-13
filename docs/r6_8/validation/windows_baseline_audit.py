"""R6.8 diagnostic fixture. It starts only disposable synthetic child processes."""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

from ragnatela import windows_process_discovery as windows
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import CollectorOwnership
from ragnatela.process_conflicts_v4 import RuntimeIdentity
from ragnatela.process_conflicts_v5 import R655_V7_COMMAND, classify_conflicts_v5
from ragnatela.scoped_resources import reserve_evidence_root
from ragnatela.windows_clock_safety import windows_clock_probe

HERE = datetime(2026, 12, 6, 12, tzinfo=UTC)
CONTEXT = get_context("spawn")
CHILD = "import os,sys\nprint(os.getpid(),flush=True)\nsys.stdin.read()\n"
PID = re.compile(r"^PID (\d+): ")


@contextmanager
def idle_child(*arguments: str):
    with subprocess.Popen(
        [sys.executable, "-B", *arguments],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None and child.stdin is not None
        worker = int(child.stdout.readline())
        try:
            yield child.pid, worker
        finally:
            child.stdin.close()
            assert child.wait(timeout=20) == 0


def sanitized_snapshot(snapshot):
    return {
        "attempts": snapshot.attempts,
        "issue_counts": dict(Counter(PID.sub("", issue) for issue in snapshot.issues)),
        "row_count": len(snapshot.rows),
    }


def measure_live_child(root: Path, argv: tuple[str, ...]):
    with idle_child(*argv) as (launcher, worker):
        samples = []
        provider_rows = []

        def native():
            table = windows.native_processes()
            samples.append({row.pid: row for row in table})
            return table

        def provider(backend):
            rows = windows._provider(backend)
            provider_rows.extend(rows)
            return rows

        snap = windows.discover_windows_v5(native=native, provider=provider)
        raw = next((row for row in provider_rows if row.process_id == worker), None)
        native_worker = samples[-1][worker]
        selected = {launcher, worker, native_worker.parent}
        if launcher in samples[-1]:
            selected.add(samples[-1][launcher].parent)
        rows = tuple(row for row in snap.rows if row.process_id in selected)
        issues = tuple(
            issue for issue in snap.issues if not (match := PID.match(issue)) or int(match[1]) in selected
        )
        # A deliberately scoped fixture tests just the synthetic child's verdict.
        # This classification is never used for operational preflight.
        child_slice = replace(snap, rows=rows, issues=issues)
        findings = classify_conflicts_v5(
            run_id="SYNTHETIC-DIAGNOSTIC",
            state_root=root / "unused",
            snapshot=child_slice,
            current_pid=os.getpid(),
            runtime=RuntimeIdentity.current(),
            now=datetime.now(UTC),
            expected_command=R655_V7_COMMAND,
        )
        verdicts = [item.classification.value for item in findings if item.process_id == worker]
        required = "AMBIGUOUS_PROCESS" if argv[0] == "-c" else "VERIFIED_NON_COLLECTOR"
        if not issues and raw is not None:
            assert verdicts == [required], verdicts
        else:
            assert not verdicts
        return {
            "launcher_pid": launcher,
            "worker_pid": worker,
            "separate_redirector_process": launcher != worker,
            "provider_has_executable": bool(raw and raw.executable_path),
            "provider_has_command_line": bool(raw and raw.command_line),
            "provider_has_creation_time": bool(raw and raw.creation_time),
            "native_has_creation_time": native_worker.created is not None,
            "actual_global": sanitized_snapshot(snap),
            "scoped_fixture_verdicts": verdicts,
            "scoped_fixture_blocking_reasons": dict(Counter(PID.sub("", text) for text in issues)),
        }


def membership_transition(script: Path, *, starts: bool):
    context = idle_child(str(script))
    identities = context.__enter__() if not starts else None
    tables = []
    active = not starts

    def native():
        nonlocal active, identities
        table = windows.native_processes()
        tables.append({row.pid for row in table})
        if len(tables) == 1:
            if starts:
                identities = context.__enter__()
                active = True
            else:
                context.__exit__(None, None, None)
                active = False
        return table

    try:
        snap = windows.discover_windows_v5(native=native)
        assert identities is not None
        _, worker = identities
        before, after = (worker in table for table in tables)
        assert (before, after) == (not starts, starts)
        actual = [
            PID.sub("", issue)
            for issue in snap.issues
            if (match := PID.match(issue)) and int(match[1]) == worker
        ]
        assert actual == ["relevant process entered or exited during native inspection"]
        return {
            "worker_pid": worker,
            "before": before,
            "after": after,
            "worker_reason": actual[0],
            "global": sanitized_snapshot(snap),
        }
    finally:
        if active:
            context.__exit__(None, None, None)


def identity_faults(script: Path):
    with idle_child(str(script)) as (_, worker):
        native = {row.pid: row for row in windows.native_processes()}
        image = native[worker]
        assert image.created_ticks is not None and image.image
        ideal = windows.ProcessRecord(
            worker, image.parent, image.created, image.name, image.image, "synthetic identity fixture"
        )
        pid_reuse = windows._reconcile(
            (ideal,),
            (image,),
            (replace(image, created_ticks=image.created_ticks + 10),),
            "CIM",
            ("SYNTHETIC",),
        )
        missing_parent = windows._reconcile((ideal,), (image,), (image,), "CIM", ("SYNTHETIC",))
        parent_issue = f"PID {image.parent}: relevant process entered or exited during native inspection"
        assert f"PID {worker}: native identity changed or PID was reused" in pid_reuse.issues
        assert parent_issue in missing_parent.issues
        no_command = windows._reconcile(
            (replace(ideal, command_line=None),), (image,), (image,), "CIM", ("SYNTHETIC",)
        )
        assert any(
            text.startswith(f"PID {worker}: required provider executable") for text in no_command.issues
        )
        return {
            "worker_pid": worker,
            "simulated_pid_reuse": sanitized_snapshot(pid_reuse),
            "parent_absent_from_all_injected_tables": sanitized_snapshot(missing_parent),
            "simulated_no_command_line": sanitized_snapshot(no_command),
        }


def owner(root: Path, now: datetime, **kwargs):
    return CollectorOwnership(
        root / "ragnatela.sqlite3",
        root / "collector.lease.json",
        stale_seconds=120,
        clock=lambda: now,
        **kwargs,
    )


def crash_acquisition(root: Path, pipe) -> None:
    def before_activation():
        pipe.send(os.getpid())
        os._exit(86)

    with reserve_evidence_root(root / "evidence"):
        owner(root, HERE, before_activation=before_activation).acquire()
    raise AssertionError("missing acquisition crash")


def crash_shutdown(root: Path, pipe) -> None:
    with reserve_evidence_root(root / "evidence"), owner(root, HERE) as lease:
        assert lease.fence is not None
        with ObservatoryStore.open_collector(lease.database_path, lease.fence, clock=lease.clock) as store:
            store.set_cursor("SYNTHETIC", "M5", "committed", HERE)
            store.heartbeat(
                service_id="R68_FIXTURE",
                process_id=os.getpid(),
                started_at=HERE,
                heartbeat_at=HERE,
                state="RUNNING",
                metrics={},
            )
            with store.transaction() as conn:
                conn.execute("UPDATE service_heartbeats SET state='STOPPED' WHERE service_id='R68_FIXTURE'")
                pipe.send(os.getpid())
                os._exit(87)
    raise AssertionError("missing shutdown crash")


def abrupt_lifecycle(root: Path, *, shutdown: bool):
    recv, send = CONTEXT.Pipe(duplex=False)
    process = CONTEXT.Process(target=crash_shutdown if shutdown else crash_acquisition, args=(root, send))
    process.start()
    send.close()
    with recv:
        assert recv.poll(20)
        pid = recv.recv()
    process.join(20)
    assert process.exitcode == (87 if shutdown else 86)
    with closing(sqlite3.connect(root / "ragnatela.sqlite3")) as reader:
        integrity = reader.execute("PRAGMA integrity_check").fetchone()[0]
        if shutdown:
            persisted = reader.execute("SELECT state FROM service_heartbeats").fetchone()[0]
            assert persisted == "RUNNING"
        else:
            assert (
                reader.execute("SELECT 1 FROM sqlite_master WHERE name='collector_ownership'").fetchone()
                is None
            )
            assert not (root / "collector.lease.json").exists()
            persisted = "NO_ACTIVE_AUTHORITY"
    recovery_time = HERE + timedelta(seconds=121 if shutdown else 0)
    with reserve_evidence_root(root / "evidence"):
        successor = owner(root, recovery_time)
        fence = successor.acquire()
        assert fence.generation == (2 if shutdown else 1)
        with ObservatoryStore.open_collector(successor.database_path, fence, clock=successor.clock) as store:
            cursor = store.get_cursor("SYNTHETIC", "M5")
            assert cursor == ("committed" if shutdown else None)
            assert store.integrity_check() == integrity == "ok"
        assert successor.release()
    return {
        "crashed_pid": pid,
        "exit": process.exitcode,
        "persisted": persisted,
        "successor_pid": os.getpid(),
        "successor_generation": fence.generation,
        "successor_released": True,
        "cursor": cursor,
        "integrity": integrity,
    }


def clock_sample():
    try:
        result = windows_clock_probe()
    except (RuntimeError, subprocess.SubprocessError, ValueError) as exc:
        return {"status": "BLOCKED", "reason": str(exc) if type(exc) is RuntimeError else type(exc).__name__}
    return {
        "status": "ACCEPTED",
        "offset_seconds": result.absolute_offset_seconds,
        "sync_error": result.last_sync_error,
        "sampled_utc": result.sampled_utc,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ragnatela-r68-fixture-") as temporary:
        root = Path(temporary)
        script = root / "independent_service.py"
        script.write_text(CHILD, encoding="utf-8")
        result = {
            "utc": datetime.now(UTC).isoformat(),
            "python": sys.version.split()[0],
            "controller_pid": os.getpid(),
            "sqlite": sqlite3.sqlite_version,
            "current_baseline": sanitized_snapshot(windows.discover_windows_v5()),
            "structured_independent_child": measure_live_child(root, (str(script),)),
            "opaque_independent_child": measure_live_child(root, ("-c", CHILD)),
            "child_entered": membership_transition(script, starts=True),
            "child_departed": membership_transition(script, starts=False),
            "identity_faults": identity_faults(script),
            "crash_acquisition": abrupt_lifecycle(root / "acquisition", shutdown=False),
            "crash_shutdown": abrupt_lifecycle(root / "shutdown", shutdown=True),
            "clock": clock_sample(),
        }
    args.output.write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print(f"Recorded frozen discovery and synthetic Windows process outcomes on {result['python']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
