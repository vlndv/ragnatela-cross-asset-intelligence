"""Fail-closed Windows collector process and SQLite ownership classification."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


class ProcessClassification(StrEnum):
    SELF_RUNNER = "SELF_RUNNER"
    LAUNCHER_HELPER = "LAUNCHER_HELPER"
    INDEPENDENT_COLLECTOR = "INDEPENDENT_COLLECTOR"
    SAME_ROOT_ACTIVE_OWNER = "SAME_ROOT_ACTIVE_OWNER"
    DIFFERENT_ROOT_COLLECTOR = "DIFFERENT_ROOT_COLLECTOR"
    VERIFIED_NON_COLLECTOR = "VERIFIED_NON_COLLECTOR"
    STALE_PROCESS_RECORD = "STALE_PROCESS_RECORD"
    AMBIGUOUS_PROCESS = "AMBIGUOUS_PROCESS"


@dataclass(frozen=True, slots=True)
class ProcessRecord:
    process_id: int
    parent_process_id: int | None
    creation_time: datetime | None
    name: str | None
    executable_path: str | None
    command_line: str | None


@dataclass(frozen=True, slots=True)
class ProcessAssessment:
    classification: ProcessClassification
    process_id: int | None
    name: str | None
    reason: str
    state_root: str | None = None

    @property
    def blocking(self) -> bool:
        return self.classification in {
            ProcessClassification.INDEPENDENT_COLLECTOR,
            ProcessClassification.SAME_ROOT_ACTIVE_OWNER,
            ProcessClassification.AMBIGUOUS_PROCESS,
        }

    def evidence(self) -> str:
        pid = "UNKNOWN" if self.process_id is None else str(self.process_id)
        name = (self.name or "UNKNOWN")[:80]
        return f"{self.classification.value}:{pid}:{name}:{self.reason[:160]}"


@dataclass(frozen=True, slots=True)
class CollectorCommand:
    command: str
    state_root: Path | None
    run_id: str | None


COLLECTOR_COMMANDS = frozenset(
    {
        "observatory-run",
        "endurance-run",
        "qualification-run",
        "r6-qualification-run",
        "r6-5-1-live-ab-run",
        "r6-5-2-live-ab-run",
    }
)
_PROCESS_CAPABLE_NAMES = frozenset(
    {"python.exe", "pythonw.exe", "ragnatela.exe", "powershell.exe", "pwsh.exe"}
)
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\S+')
_PS_COLLECTOR = re.compile(
    r"(?i)(?:^|[;&|]\s*|\b(?:start-process|call)\s+|"
    r"-(?:command|c)\s+[\"']?\s*&?\s*)"
    r"(?:[\"']?[^\s\"']*[\\/])?ragnatela(?:\.exe)?[\"']?\s+"
    r"(?P<command>observatory-run|endurance-run|qualification-run|r6-qualification-run|"
    r"r6-5-[12]-live-ab-run)(?=\s|$)"
)


def _utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def _tokens(command_line: str) -> list[str]:
    return [match.group(0).strip('"') for match in _TOKEN.finditer(command_line)]


def _option(tokens: Sequence[str], name: str) -> str | None:
    for index, token in enumerate(tokens):
        if token == name and index + 1 < len(tokens):
            return tokens[index + 1]
        prefix = name + "="
        if token.startswith(prefix):
            return token[len(prefix) :]
    return None


def _command_index(tokens: Sequence[str]) -> int | None:
    if not tokens:
        return None
    executable = Path(tokens[0]).name.casefold()
    if executable in {"ragnatela", "ragnatela.exe"}:
        return 1
    if executable in {"python", "python.exe", "pythonw", "pythonw.exe"}:
        for index in range(1, len(tokens) - 1):
            if tokens[index] == "-m" and tokens[index + 1].casefold() == "ragnatela.cli":
                return index + 2
            if Path(tokens[index]).as_posix().casefold().endswith("/ragnatela/cli.py"):
                return index + 1
    return None


def parse_collector_command(command_line: str) -> CollectorCommand | None:
    """Recognize an executable collector invocation, not mere RAGNATELA-related text."""
    tokens = _tokens(command_line)
    index = _command_index(tokens)
    if index is not None and index < len(tokens):
        command = tokens[index].casefold()
        if command in COLLECTOR_COMMANDS:
            tail = tokens[index + 1 :]
            root = _option(tail, "--state-root")
            run_id = _option(tail, "--run-id")
            return CollectorCommand(command, Path(root).resolve() if root else None, run_id)

    executable = Path(tokens[0]).name.casefold() if tokens else ""
    if executable not in {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}:
        return None
    match = _PS_COLLECTOR.search(command_line)
    if match is None:
        return None
    tail = _tokens(command_line[match.end() :])
    root = _option(tail, "--state-root")
    run_id = _option(tail, "--run-id")
    return CollectorCommand(match.group("command").casefold(), Path(root).resolve() if root else None, run_id)


def discover_windows_processes() -> tuple[ProcessRecord, ...]:
    if os.name != "nt":
        raise RuntimeError("Windows process inspection is required")
    powershell = (
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    # No collector search terms are embedded in this helper command line.
    script = (
        "Get-CimInstance Win32_Process | ForEach-Object { [pscustomobject]@{"
        "ProcessId=[int]$_.ProcessId;ParentProcessId=[int]$_.ParentProcessId;"
        "CreationTime=if($_.CreationDate){$_.CreationDate.ToUniversalTime().ToString('o')}else{$null};"
        "Name=$_.Name;ExecutablePath=$_.ExecutablePath;CommandLine=$_.CommandLine} } | "
        "ConvertTo-Json -Compress"
    )
    completed = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    raw = json.loads(completed.stdout or "[]")
    rows = raw if isinstance(raw, list) else [raw]
    result: list[ProcessRecord] = []
    for item in rows:
        if not isinstance(item, dict):
            raise TypeError("CIM process response contains a non-object")
        result.append(
            ProcessRecord(
                process_id=int(item["ProcessId"]),
                parent_process_id=(
                    int(item["ParentProcessId"]) if item.get("ParentProcessId") is not None else None
                ),
                creation_time=_utc(item.get("CreationTime")),
                name=item.get("Name"),
                executable_path=item.get("ExecutablePath"),
                command_line=item.get("CommandLine"),
            )
        )
    return tuple(result)


def _same_root(left: Path, right: Path) -> bool:
    return os.path.normcase(str(left.resolve())) == os.path.normcase(str(right.resolve()))


def _lineage(processes: Sequence[ProcessRecord], current_pid: int) -> set[int]:
    parents = {row.process_id: row.parent_process_id for row in processes}
    related = {current_pid}
    cursor = current_pid
    while parents.get(cursor) not in {None, 0} and parents[cursor] not in related:
        cursor = int(parents[cursor])  # type: ignore[arg-type]
        related.add(cursor)
    changed = True
    while changed:
        changed = False
        for child, parent in parents.items():
            if parent in related and child not in related:
                related.add(child)
                changed = True
    return related


def _ancestors(processes: Sequence[ProcessRecord], current_pid: int) -> set[int]:
    parents = {row.process_id: row.parent_process_id for row in processes}
    result: set[int] = set()
    cursor = current_pid
    while parents.get(cursor) not in {None, 0} and parents[cursor] not in result:
        cursor = int(parents[cursor])  # type: ignore[arg-type]
        result.add(cursor)
    return result


def _sqlite_assessment(
    state_root: Path, *, now: datetime, process_by_pid: dict[int, ProcessRecord]
) -> ProcessAssessment | None:
    database = state_root / "ragnatela.sqlite3"
    if not database.exists():
        return None
    try:
        uri = f"file:{database.resolve().as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=2)
        connection.row_factory = sqlite3.Row
        try:
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='collector_ownership'"
            ).fetchone()
            if not exists:
                return None
            row = connection.execute(
                "SELECT process_id,acquired_at,heartbeat_at,stale_seconds,state "
                "FROM collector_ownership WHERE singleton_id=1"
            ).fetchone()
        finally:
            connection.close()
    except (OSError, sqlite3.Error) as exc:
        return ProcessAssessment(
            ProcessClassification.AMBIGUOUS_PROCESS,
            None,
            "ragnatela.sqlite3",
            f"authoritative ownership unreadable ({type(exc).__name__})",
            str(state_root.resolve()),
        )
    if row is None or row["state"] == "RELEASED":
        return None
    if row["state"] != "ACTIVE":
        return ProcessAssessment(
            ProcessClassification.AMBIGUOUS_PROCESS,
            int(row["process_id"]),
            "ragnatela.sqlite3",
            "unknown authoritative ownership state",
            str(state_root.resolve()),
        )
    heartbeat = _utc(str(row["heartbeat_at"]))
    acquired = _utc(str(row["acquired_at"]))
    if heartbeat is None or acquired is None:
        return ProcessAssessment(
            ProcessClassification.AMBIGUOUS_PROCESS,
            int(row["process_id"]),
            "ragnatela.sqlite3",
            "invalid authoritative ownership timestamps",
            str(state_root.resolve()),
        )
    age = (now.astimezone(UTC) - heartbeat).total_seconds()
    if age < 0:
        return ProcessAssessment(
            ProcessClassification.AMBIGUOUS_PROCESS,
            int(row["process_id"]),
            "ragnatela.sqlite3",
            "authoritative heartbeat is in the future",
            str(state_root.resolve()),
        )
    if age < float(row["stale_seconds"]):
        return ProcessAssessment(
            ProcessClassification.SAME_ROOT_ACTIVE_OWNER,
            int(row["process_id"]),
            "ragnatela.sqlite3",
            "fresh authoritative SQLite ownership generation",
            str(state_root.resolve()),
        )
    process = process_by_pid.get(int(row["process_id"]))
    reason = "expired authoritative SQLite ownership generation"
    if process and process.creation_time and process.creation_time > acquired:
        reason += "; PID was reused after acquisition"
    return ProcessAssessment(
        ProcessClassification.STALE_PROCESS_RECORD,
        int(row["process_id"]),
        process.name if process else "ragnatela.sqlite3",
        reason,
        str(state_root.resolve()),
    )


def classify_conflicts(
    *,
    run_id: str,
    state_root: Path,
    processes: Sequence[ProcessRecord],
    current_pid: int,
    now: datetime,
    process_exists: Callable[[int], bool] | None = None,
) -> tuple[ProcessAssessment, ...]:
    target = state_root.resolve()
    by_pid = {row.process_id: row for row in processes}
    related = _lineage(processes, current_pid)
    ancestors = _ancestors(processes, current_pid)
    self_record = by_pid.get(current_pid)
    self_command = (
        parse_collector_command(self_record.command_line)
        if self_record is not None and self_record.command_line is not None
        else None
    )
    validated_self = bool(
        self_record is not None
        and self_record.creation_time is not None
        and self_record.executable_path
        and self_command is not None
        and self_command.state_root is not None
        and _same_root(self_command.state_root, target)
        and (not self_command.command.startswith("r6-5-") or self_command.run_id == run_id)
    )
    assessments: list[ProcessAssessment] = []
    ownership = _sqlite_assessment(target, now=now, process_by_pid=by_pid)
    if ownership is not None:
        assessments.append(ownership)

    for row in processes:
        name = (row.name or "").casefold()
        executable_name = Path(row.executable_path or row.name or "").name.casefold()
        capable = name in _PROCESS_CAPABLE_NAMES or executable_name in _PROCESS_CAPABLE_NAMES
        if row.process_id == current_pid:
            if not validated_self:
                assessments.append(
                    ProcessAssessment(
                        ProcessClassification.AMBIGUOUS_PROCESS,
                        row.process_id,
                        row.name,
                        "current PID lacks exact command, state-root, or run identity",
                    )
                )
            else:
                assessments.append(
                    ProcessAssessment(
                        ProcessClassification.SELF_RUNNER,
                        row.process_id,
                        row.name,
                        "current PID has exact executable collector role and bound identities",
                        str(target),
                    )
                )
            continue
        if process_exists is not None and not process_exists(row.process_id):
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.STALE_PROCESS_RECORD,
                    row.process_id,
                    row.name,
                    "process exited during inspection",
                )
            )
            continue
        if not capable:
            continue
        if row.command_line is None or row.creation_time is None:
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.AMBIGUOUS_PROCESS,
                    row.process_id,
                    row.name,
                    "collector-capable process identity is inaccessible",
                )
            )
            continue
        collector = parse_collector_command(row.command_line)
        if collector is None:
            if row.process_id in related and executable_name in {"powershell.exe", "pwsh.exe"}:
                assessments.append(
                    ProcessAssessment(
                        ProcessClassification.LAUNCHER_HELPER,
                        row.process_id,
                        row.name,
                        "lineage process has no executable collector command",
                    )
                )
            continue
        if collector.state_root is None:
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.AMBIGUOUS_PROCESS,
                    row.process_id,
                    row.name,
                    f"{collector.command} has no explicit state-root identity",
                )
            )
        elif (
            validated_self
            and row.process_id in ancestors
            and executable_name in {"powershell.exe", "pwsh.exe"}
            and collector.command == self_command.command  # type: ignore[union-attr]
            and collector.run_id == self_command.run_id  # type: ignore[union-attr]
            and _same_root(collector.state_root, target)
        ):
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.LAUNCHER_HELPER,
                    row.process_id,
                    row.name,
                    "ancestor launch command exactly matches validated current runner identities",
                    str(collector.state_root),
                )
            )
        elif _same_root(collector.state_root, target):
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.INDEPENDENT_COLLECTOR,
                    row.process_id,
                    row.name,
                    f"exact {collector.command} invocation binds the target state root",
                    str(collector.state_root),
                )
            )
        else:
            assessments.append(
                ProcessAssessment(
                    ProcessClassification.DIFFERENT_ROOT_COLLECTOR,
                    row.process_id,
                    row.name,
                    f"exact {collector.command} invocation binds a different state root",
                    str(collector.state_root),
                )
            )
    return tuple(assessments)


def probe_conflicts(
    run_id: str,
    state_root: Path,
    *,
    discovery: Callable[[], Sequence[ProcessRecord]] = discover_windows_processes,
    current_pid: int | None = None,
    now: datetime | None = None,
    process_exists: Callable[[int], bool] | None = None,
) -> tuple[str, ...]:
    try:
        processes = tuple(discovery())
    except Exception as exc:  # noqa: BLE001 - discovery failure must fail closed
        return (
            ProcessAssessment(
                ProcessClassification.AMBIGUOUS_PROCESS,
                None,
                "Win32_Process",
                f"process discovery failed ({type(exc).__name__})",
            ).evidence(),
        )
    assessments = classify_conflicts(
        run_id=run_id,
        state_root=state_root,
        processes=processes,
        current_pid=os.getpid() if current_pid is None else current_pid,
        now=datetime.now(UTC) if now is None else now,
        process_exists=process_exists,
    )
    return tuple(item.evidence() for item in assessments if item.blocking)


__all__ = [
    "CollectorCommand",
    "ProcessAssessment",
    "ProcessClassification",
    "ProcessRecord",
    "classify_conflicts",
    "discover_windows_processes",
    "parse_collector_command",
    "probe_conflicts",
]
