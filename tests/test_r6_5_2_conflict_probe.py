from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ragnatela.observatory_contracts import iso
from ragnatela.ownership import ActiveOwnershipError, CollectorOwnership, ensure_ownership_schema
from ragnatela.process_conflicts import (
    ProcessClassification,
    ProcessRecord,
    classify_conflicts,
    parse_collector_command,
    probe_conflicts,
)

NOW = datetime(2026, 12, 7, 16, 26, 17, 198294, tzinfo=UTC)
RUN_ID = "R6-5-2-LIVE-AB-PROPOSED-001"
PYTHON_PID = 23980
POWERSHELL_PID = 24004


def record(
    pid: int,
    command: str | None,
    *,
    parent: int | None = 1,
    name: str = "python.exe",
    executable: str | None = r"C:\Python314\python.exe",
    created: datetime | None = NOW - timedelta(seconds=10),
) -> ProcessRecord:
    return ProcessRecord(pid, parent, created, name, executable, command)


def runner(state: Path) -> ProcessRecord:
    return record(
        PYTHON_PID,
        f"ragnatela.exe r6-5-2-live-ab-run --run-id {RUN_ID} --state-root {state}",
        executable=r"C:\venv\Scripts\ragnatela.exe",
        name="ragnatela.exe",
    )


def assessments(state: Path, *rows: ProcessRecord, exists=None):
    return classify_conflicts(
        run_id=RUN_ID,
        state_root=state,
        processes=rows,
        current_pid=PYTHON_PID,
        now=NOW,
        process_exists=exists,
    )


def classes(rows) -> set[ProcessClassification]:
    return {row.classification for row in rows}


def write_ownership(
    state: Path,
    *,
    owner_pid: int,
    heartbeat: datetime,
    acquired: datetime | None = None,
    stale_seconds: float = 120,
    ownership_state: str = "ACTIVE",
) -> None:
    state.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(state / "ragnatela.sqlite3")
    ensure_ownership_schema(connection)
    connection.execute(
        "INSERT INTO collector_ownership VALUES(1,?,?,?,?,?,?,?, ?,?)",
        (
            "owner",
            "token",
            1,
            owner_pid,
            iso(acquired or heartbeat),
            iso(heartbeat),
            stale_seconds,
            ownership_state,
            iso(NOW) if ownership_state == "RELEASED" else None,
        ),
    )
    connection.commit()
    connection.close()


def test_current_runner_only_is_self_runner(tmp_path: Path) -> None:
    rows = assessments(tmp_path, runner(tmp_path))
    assert classes(rows) == {ProcessClassification.SELF_RUNNER}
    assert not any(row.blocking for row in rows)


def test_powershell_launcher_with_harmless_child_is_not_a_collector(tmp_path: Path) -> None:
    helper = record(
        POWERSHELL_PID,
        'powershell.exe -Command "Write-Output harmless"',
        parent=PYTHON_PID,
        name="powershell.exe",
        executable=r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    )
    rows = assessments(tmp_path, runner(tmp_path), helper)
    assert ProcessClassification.LAUNCHER_HELPER in classes(rows)
    assert not any(row.blocking for row in rows)


def test_exact_powershell_parent_launch_is_validated_as_helper(tmp_path: Path) -> None:
    launcher = record(
        22000,
        f"powershell.exe -Command ragnatela.exe r6-5-2-live-ab-run --run-id {RUN_ID} --state-root {tmp_path}",
        parent=1,
        name="powershell.exe",
        executable=r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    )
    current = record(
        PYTHON_PID,
        f"ragnatela.exe r6-5-2-live-ab-run --run-id {RUN_ID} --state-root {tmp_path}",
        parent=launcher.process_id,
        executable=r"C:\venv\Scripts\ragnatela.exe",
        name="ragnatela.exe",
    )
    rows = assessments(tmp_path, launcher, current)
    assert classes(rows) == {
        ProcessClassification.SELF_RUNNER,
        ProcessClassification.LAUNCHER_HELPER,
    }
    assert not any(row.blocking for row in rows)


def test_powershell_child_executing_genuine_collector_is_blocked(tmp_path: Path) -> None:
    helper = record(
        POWERSHELL_PID,
        f"powershell.exe -Command \"& 'C:\\venv\\Scripts\\ragnatela.exe' "
        f'observatory-run --state-root {tmp_path}"',
        parent=PYTHON_PID,
        name="powershell.exe",
        executable=r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    )
    rows = assessments(tmp_path, runner(tmp_path), helper)
    assert ProcessClassification.INDEPENDENT_COLLECTOR in classes(rows)
    assert any(row.blocking for row in rows)


def test_independent_same_root_collector_is_blocked(tmp_path: Path) -> None:
    other = record(31000, f"ragnatela.exe observatory-run --state-root {tmp_path}")
    rows = assessments(tmp_path, runner(tmp_path), other)
    assert ProcessClassification.INDEPENDENT_COLLECTOR in classes(rows)


def test_independent_different_root_collector_is_not_competing(tmp_path: Path) -> None:
    other_root = tmp_path / "other"
    other = record(31000, f"ragnatela.exe observatory-run --state-root {other_root}")
    rows = assessments(tmp_path / "target", runner(tmp_path / "target"), other)
    assert ProcessClassification.DIFFERENT_ROOT_COLLECTOR in classes(rows)
    assert not any(row.blocking for row in rows)


def test_existing_active_sqlite_owner_is_blocked(tmp_path: Path) -> None:
    write_ownership(tmp_path, owner_pid=31000, heartbeat=NOW - timedelta(seconds=1))
    rows = assessments(tmp_path, runner(tmp_path))
    assert ProcessClassification.SAME_ROOT_ACTIVE_OWNER in classes(rows)
    assert any(row.blocking for row in rows)


def test_released_ownership_generation_is_not_blocking(tmp_path: Path) -> None:
    write_ownership(
        tmp_path,
        owner_pid=31000,
        heartbeat=NOW - timedelta(seconds=1),
        ownership_state="RELEASED",
    )
    rows = assessments(tmp_path, runner(tmp_path))
    assert classes(rows) == {ProcessClassification.SELF_RUNNER}


def test_stale_pid_without_process_is_a_non_authoritative_record(tmp_path: Path) -> None:
    write_ownership(tmp_path, owner_pid=31000, heartbeat=NOW - timedelta(seconds=121))
    rows = assessments(tmp_path, runner(tmp_path))
    assert ProcessClassification.STALE_PROCESS_RECORD in classes(rows)
    assert not any(row.blocking for row in rows)


def test_pid_reuse_is_detected_from_creation_after_acquisition(tmp_path: Path) -> None:
    acquired = NOW - timedelta(minutes=10)
    write_ownership(
        tmp_path,
        owner_pid=31000,
        heartbeat=NOW - timedelta(seconds=121),
        acquired=acquired,
    )
    reused = record(
        31000,
        "python.exe unrelated.py",
        created=NOW - timedelta(seconds=5),
    )
    rows = assessments(tmp_path, runner(tmp_path), reused)
    stale = next(row for row in rows if row.classification is ProcessClassification.STALE_PROCESS_RECORD)
    assert "PID was reused" in stale.reason
    assert not stale.blocking


def test_missing_command_line_permission_fails_closed(tmp_path: Path) -> None:
    hidden = record(31000, None)
    rows = assessments(tmp_path, runner(tmp_path), hidden)
    assert ProcessClassification.AMBIGUOUS_PROCESS in classes(rows)
    assert any(row.blocking for row in rows)


def test_inaccessible_cim_process_information_fails_closed(tmp_path: Path) -> None:
    def denied():
        raise PermissionError("CIM denied")

    conflicts = probe_conflicts(RUN_ID, tmp_path, discovery=denied, current_pid=PYTHON_PID, now=NOW)
    assert len(conflicts) == 1
    assert conflicts[0].startswith("AMBIGUOUS_PROCESS:")


def test_ambiguous_collector_without_state_root_fails_closed(tmp_path: Path) -> None:
    other = record(31000, "ragnatela.exe observatory-run")
    rows = assessments(tmp_path, runner(tmp_path), other)
    assert ProcessClassification.AMBIGUOUS_PROCESS in classes(rows)


def test_simultaneous_collector_startup_has_exactly_one_sqlite_winner(tmp_path: Path) -> None:
    database = tmp_path / "ragnatela.sqlite3"
    lease = tmp_path / "collector.lease.json"
    barrier = threading.Barrier(2)
    release = threading.Event()
    results: list[str] = []

    def contend() -> None:
        owner = CollectorOwnership(database, lease, stale_seconds=120, timeout=5)
        barrier.wait()
        try:
            owner.acquire()
        except ActiveOwnershipError:
            results.append("BLOCKED")
        else:
            results.append("ACQUIRED")
            release.wait(5)
            owner.release()

    threads = [threading.Thread(target=contend) for _ in range(2)]
    for thread in threads:
        thread.start()
    while len(results) < 2 and any(thread.is_alive() for thread in threads):
        if "BLOCKED" in results:
            release.set()
        for thread in threads:
            thread.join(0.02)
    release.set()
    for thread in threads:
        thread.join(5)
    assert sorted(results) == ["ACQUIRED", "BLOCKED"]


def test_process_exit_during_inspection_is_stale_not_owner_evidence(tmp_path: Path) -> None:
    exited = record(31000, f"ragnatela.exe observatory-run --state-root {tmp_path}")
    rows = assessments(
        tmp_path,
        runner(tmp_path),
        exited,
        exists=lambda pid: pid != exited.process_id,
    )
    assert ProcessClassification.STALE_PROCESS_RECORD in classes(rows)
    assert not any(row.blocking for row in rows)


def test_exact_original_false_positive_fixture_is_reproduced_then_corrected(tmp_path: Path) -> None:
    legacy_script = (
        "$p=Get-CimInstance Win32_Process | Where-Object {"
        f"$_.ProcessId -ne {PYTHON_PID} -and $_.CommandLine -match 'ragnatela' -and "
        "$_.CommandLine -match '(observatory-run|qualification-run|live-ab-run)' };"
        '$p | ForEach-Object { "$($_.ProcessId):$($_.Name)" }'
    )
    helper_command = "powershell.exe -NoProfile -NonInteractive -Command " + legacy_script
    helper = record(
        POWERSHELL_PID,
        helper_command,
        parent=PYTHON_PID,
        name="powershell.exe",
        executable=r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    )
    legacy_matches = [
        row
        for row in (runner(tmp_path), helper)
        if row.process_id != PYTHON_PID
        and row.command_line
        and "ragnatela" in row.command_line.casefold()
        and any(
            term in row.command_line.casefold()
            for term in ("observatory-run", "qualification-run", "live-ab-run")
        )
    ]
    assert [(row.process_id, row.name) for row in legacy_matches] == [(POWERSHELL_PID, "powershell.exe")]
    assert parse_collector_command(helper_command) is None
    rows = assessments(tmp_path, runner(tmp_path), helper)
    assert ProcessClassification.LAUNCHER_HELPER in classes(rows)
    assert not any(row.blocking for row in rows)


def test_current_pid_is_not_whitelisted_without_validated_role(tmp_path: Path) -> None:
    fake_self = record(PYTHON_PID, "python.exe unrelated.py")
    rows = assessments(tmp_path, fake_self)
    assert classes(rows) == {ProcessClassification.AMBIGUOUS_PROCESS}


@pytest.mark.parametrize("state", ["BROKEN", "UNKNOWN"])
def test_unknown_sqlite_ownership_state_fails_closed(tmp_path: Path, state: str) -> None:
    write_ownership(
        tmp_path,
        owner_pid=31000,
        heartbeat=NOW - timedelta(seconds=1),
        ownership_state=state,
    )
    rows = assessments(tmp_path, runner(tmp_path))
    assert ProcessClassification.AMBIGUOUS_PROCESS in classes(rows)
