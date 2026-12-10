"""Fail-closed validation of the Windows CLI process chain used by R6.5.3."""

from __future__ import annotations

import ntpath
import os
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from ragnatela.process_conflicts import (
    _PROCESS_CAPABLE_NAMES,
    COLLECTOR_COMMANDS,
    ProcessAssessment,
    ProcessClassification,
    ProcessRecord,
    _same_root,
    _sqlite_assessment,
    discover_windows_processes,
    parse_collector_command,
)

R653_COMMAND = "r6-5-3-live-ab-run"
WINDOWS_LAUNCH_POLICY_V4 = "EXACT_WINDOWS_CLI_CHAIN_AND_SQLITE_OWNERSHIP_V4"
_COLLECTORS = COLLECTOR_COMMANDS | {R653_COMMAND}
_PS_CONSOLE = re.compile(
    r"""(?i)(?:^|[;&|]\s*|\b(?:start-process|call)\s+|-(?:command|c)\s+["']?\s*&?\s*)"""
    r"""(?P<launcher>"(?:[^"\r\n]*[\\/])?ragnatela(?:\.exe)?"|"""
    r"""'(?:[^'\r\n]*[\\/])?ragnatela(?:\.exe)?'|(?:[^\s"']*[\\/])?ragnatela(?:\.exe)?)\s+"""
    rf"(?P<command>{'|'.join(sorted(_COLLECTORS))})(?=\s|$)"
)
_PYTHON = frozenset({"python.exe", "pythonw.exe"})
_POWERSHELL = frozenset({"powershell.exe", "pwsh.exe"})
_PYTHON_FLAGS = frozenset(
    {"-b", "-bb", "-B", "-d", "-E", "-I", "-O", "-OO", "-P", "-q", "-s", "-S", "-u", "-v", "-vv", "-x"}
)


def _name(path: str) -> str:
    name = ntpath.basename(path).casefold()
    return name if name.endswith(".exe") else name + ".exe"


def _absolute_image(path: str) -> bool:
    return bool(ntpath.splitdrive(path)[0]) and ntpath.isabs(path)


def _same_image(left: str, right: str) -> bool:
    return (
        _absolute_image(left)
        and _absolute_image(right)
        and (ntpath.normcase(ntpath.normpath(left)) == ntpath.normcase(ntpath.normpath(right)))
    )


def _windows_argv(command_line: str) -> tuple[str, ...]:
    """Split the supported Windows CLI quoting forms without evaluating anything."""
    argv: list[str] = []
    word: list[str] = []
    quoted = started = False
    index = 0
    while index < len(command_line):
        char = command_line[index]
        if char in " \t" and not quoted:
            if started:
                argv.append("".join(word))
                word.clear()
                started = False
            index += 1
            continue
        started = True
        if char == "\\":
            end = index
            while end < len(command_line) and command_line[end] == "\\":
                end += 1
            if end < len(command_line) and command_line[end] == '"':
                count = end - index
                word.append("\\" * (count // 2))
                if count % 2:
                    word.append('"')
                    index = end + 1
                    continue
            else:
                word.append(command_line[index:end])
            index = end
            continue
        if char == '"':
            if quoted and index + 1 < len(command_line) and command_line[index + 1] == '"':
                word.append('"')
                index += 2
                continue
            quoted = not quoted
        else:
            word.append(char)
        index += 1
    if quoted:
        raise ValueError("unterminated Windows command-line quote")
    if started:
        argv.append("".join(word))
    return tuple(argv)


def _unique_option(args: tuple[str, ...], key: str) -> str | None:
    values = []
    for index, arg in enumerate(args):
        if arg == "--":
            break
        if arg == key:
            value = args[index + 1] if index + 1 < len(args) else ""
            values.append(value if not value.startswith("--") else "")
        elif arg.startswith(key + "="):
            values.append(arg[len(key) + 1 :])
        elif arg.startswith("--") and key.startswith(arg.split("=", 1)[0]):
            # Older collector parsers may accept an abbreviated option that overrides the exact one.
            return None
    return values[0] if len(values) == 1 and values[0] else None


@dataclass(frozen=True, slots=True)
class RuntimeIdentity:
    executable: str
    base_executable: str
    original_args: tuple[str, ...]

    @classmethod
    def current(cls) -> RuntimeIdentity:
        return cls(sys.executable, getattr(sys, "_base_executable", sys.executable), tuple(sys.orig_argv[1:]))


@dataclass(frozen=True, slots=True)
class _Invocation:
    kind: str
    command: str
    args: tuple[str, ...]
    launcher_image: str | None = None

    @property
    def state_root(self) -> Path | None:
        raw = _unique_option(self.args, "--state-root")
        return Path(raw) if raw and Path(raw).is_absolute() else None

    @property
    def run_id(self) -> str | None:
        return _unique_option(self.args, "--run-id")


def _python_entry_index(argv: tuple[str, ...]) -> int:
    index = 1
    while index < len(argv):
        option = argv[index]
        if option in {"-W", "-X"}:
            index += 2
        elif option in _PYTHON_FLAGS or option.startswith(("-W", "-X", "--check-hash-based-pycs=")):
            index += 1
        elif option == "--check-hash-based-pycs":
            index += 2
        else:
            break
    return index


def _invocation(
    argv: tuple[str, ...],
    command_line: str,
    *,
    collectors: frozenset[str] = _COLLECTORS,
    shell_pattern: re.Pattern[str] = _PS_CONSOLE,
) -> _Invocation | None:
    executable = _name(argv[0])
    index = 1
    launcher_image = None
    if executable == "ragnatela.exe":
        kind = "console"
    elif executable in _PYTHON:
        index = _python_entry_index(argv)
        if index + 1 < len(argv) and argv[index] == "-m" and argv[index + 1] == "ragnatela":
            kind = "module"
            index += 2
        elif index < len(argv) and _name(argv[index]) == "ragnatela.exe":
            kind = "console_worker"
            launcher_image = argv[index]
            index += 1
        else:
            legacy = parse_collector_command(command_line)
            if legacy is None:
                return None
            # Legacy/inert Python shapes still count as potential competitors.
            index = next(i for i, arg in enumerate(argv) if arg.casefold() == legacy.command)
            kind = "legacy"
    elif executable in _POWERSHELL:
        match = shell_pattern.search(command_line)
        if match is None:
            return None
        return _Invocation(
            "shell",
            match["command"].casefold(),
            _windows_argv(command_line[match.end() :]),
            match["launcher"].strip("\"'"),
        )
    else:
        return None
    if index >= len(argv) or argv[index].casefold() not in collectors:
        return None
    return _Invocation(kind, argv[index].casefold(), argv[index + 1 :], launcher_image)


def _metadata(row: ProcessRecord, *, redirector_argv0: str | None = None) -> tuple[str, ...]:
    if (
        not row.command_line
        or not row.executable_path
        or not _absolute_image(row.executable_path)
        or row.creation_time is None
        or row.creation_time.utcoffset() is None
    ):
        raise ValueError("collector-capable process identity is inaccessible")
    argv = _windows_argv(row.command_line)
    reported = _name(row.executable_path)
    if not argv or _name(argv[0]) != reported or _name(row.name or "") != reported:
        raise ValueError("process image name does not match command-line executable")
    if (
        ntpath.basename(argv[0]) != argv[0]
        and not _same_image(argv[0], row.executable_path)
        and not (redirector_argv0 and _same_image(argv[0], redirector_argv0))
    ):
        raise ValueError("process image path does not match command-line executable")
    return argv


def _parent(child: ProcessRecord, rows: dict[int, ProcessRecord], visited: set[int]) -> ProcessRecord:
    parent = rows.get(child.parent_process_id or 0)
    if parent is None or parent.process_id in visited:
        raise ValueError("required launcher parent is missing or cyclic")
    if (
        parent.creation_time is None
        or parent.creation_time.utcoffset() is None
        or child.creation_time is None
        or child.creation_time.utcoffset() is None
        or parent.creation_time > child.creation_time
    ):
        raise ValueError("launcher ancestry creation times are missing or inconsistent")
    visited.add(parent.process_id)
    return parent


def _self_chain(
    rows: dict[int, ProcessRecord],
    current_pid: int,
    runtime: RuntimeIdentity,
    run_id: str,
    state_root: Path,
    *,
    expected_command: str = R653_COMMAND,
    parse: Callable[[tuple[str, ...], str], _Invocation | None] = _invocation,
) -> set[int]:
    current = rows.get(current_pid)
    if current is None:
        raise ValueError("current process missing from Windows discovery")
    redirected = not _same_image(runtime.executable, runtime.base_executable)
    # Python 3.14 can preserve the redirector's argv[0] in the base process. That
    # alias is usable only here, where both real images and the parent link are checked.
    argv = _metadata(current, redirector_argv0=runtime.executable if redirected else None)
    invocation = parse(argv, current.command_line or "")
    if (
        invocation is None
        or invocation.kind not in {"module", "console_worker"}
        or invocation.command != expected_command
        or invocation.run_id != run_id
        or invocation.state_root is None
        or not _same_root(invocation.state_root, state_root)
        or argv[1:] != runtime.original_args
        or not _same_image(current.executable_path or "", runtime.base_executable)
    ):
        version = "R6.5.3 " if expected_command == R653_COMMAND else "R6.5.4 "
        raise ValueError(
            f"current process lacks the exact {version}executable, arguments, run or root binding"
        )

    helpers: set[int] = set()
    visited = {current_pid}
    top = current
    if redirected:
        redirector = _parent(top, rows, visited)
        if not _same_image(redirector.executable_path or "", runtime.executable) or (
            _metadata(redirector)[1:] != argv[1:]
        ):
            raise ValueError("Python redirector does not match the bound interpreter and command line")
        helpers.add(redirector.process_id)
        top = redirector
    if invocation.kind == "console_worker":
        launcher = _parent(top, rows, visited)
        launcher_path = invocation.launcher_image or ""
        expected_path = ntpath.join(ntpath.dirname(runtime.executable), "ragnatela.exe")
        launch_argv = _metadata(launcher)
        if (
            not _same_image(launcher.executable_path or "", launcher_path)
            or not _same_image(launcher_path, expected_path)
            or launch_argv[1:] != (invocation.command, *invocation.args)
        ):
            raise ValueError("console launcher does not match the bound executable and command line")
        helpers.add(launcher.process_id)
        top = launcher

    # Only the immediate boundary shell can be an attested shell helper.
    shell = _parent(top, rows, visited)
    if _name(shell.name or "") in _POWERSHELL or _name(shell.executable_path or "") in _POWERSHELL:
        shell_argv = _metadata(shell)
        shell_call = parse(shell_argv, shell.command_line or "")
        if shell_call is None or (
            invocation.kind == "console_worker"
            and shell_call.kind == "shell"
            and shell_call.command == invocation.command
            and shell_call.args == invocation.args
            and _same_image(shell_call.launcher_image or "", invocation.launcher_image or "")
        ):
            helpers.add(shell.process_id)
    return helpers


def classify_conflicts_v4(
    *,
    run_id: str,
    state_root: Path,
    processes: Sequence[ProcessRecord],
    current_pid: int,
    runtime: RuntimeIdentity,
    now: datetime,
) -> tuple[ProcessAssessment, ...]:
    """Exempt only an attested launch chain, never a process-name class."""
    target = state_root.resolve()
    by_pid = {row.process_id: row for row in processes}
    ambiguous = ProcessClassification.AMBIGUOUS_PROCESS
    if len(by_pid) != len(processes):
        return (ProcessAssessment(ambiguous, None, "Win32_Process", "duplicate PID in process snapshot"),)
    output: list[ProcessAssessment] = []
    owner = _sqlite_assessment(target, now=now, process_by_pid=by_pid)
    if owner is not None:
        output.append(owner)
    self_record = by_pid.get(current_pid)
    self_name = self_record.name if self_record else None
    try:
        helpers = _self_chain(by_pid, current_pid, runtime, run_id, target)
    except (ValueError, OSError) as exc:
        helpers = set()
        output.append(ProcessAssessment(ambiguous, current_pid, self_name, str(exc)))
    else:
        output.append(
            ProcessAssessment(
                ProcessClassification.SELF_RUNNER,
                current_pid,
                self_name,
                "exact runtime identity, command, state root and launcher ancestry",
                str(target),
            )
        )
    for row in processes:
        if row.process_id == current_pid:
            continue
        if row.process_id in helpers:
            output.append(
                ProcessAssessment(
                    ProcessClassification.LAUNCHER_HELPER,
                    row.process_id,
                    row.name,
                    "validated launch-chain image, command and chronological parent link",
                )
            )
            continue
        if not {_name(row.name or ""), _name(row.executable_path or "")} & _PROCESS_CAPABLE_NAMES:
            continue
        try:
            invocation = _invocation(_metadata(row), row.command_line or "")
            if invocation is None:
                continue
            root = invocation.state_root
            if root is None:
                raise ValueError("collector command lacks one explicit absolute state root")
            same = _same_root(root, target)
        except (ValueError, OSError) as exc:
            output.append(ProcessAssessment(ambiguous, row.process_id, row.name, str(exc)))
            continue
        output.append(
            ProcessAssessment(
                ProcessClassification.INDEPENDENT_COLLECTOR
                if same
                else ProcessClassification.DIFFERENT_ROOT_COLLECTOR,
                row.process_id,
                row.name,
                "collector command binds the target state root" if same else "collector binds another root",
                str(root),
            )
        )
    return tuple(output)


def probe_conflicts_v4(
    run_id: str,
    state_root: Path,
    *,
    discovery: Callable[[], Sequence[ProcessRecord]] = discover_windows_processes,
) -> tuple[str, ...]:
    try:
        assessments = classify_conflicts_v4(
            run_id=run_id,
            state_root=state_root,
            processes=tuple(discovery()),
            current_pid=os.getpid(),
            runtime=RuntimeIdentity.current(),
            now=datetime.now(UTC),
        )
    except Exception as exc:  # noqa: BLE001 - missing discovery/ownership evidence never authorizes
        assessments = (
            ProcessAssessment(
                ProcessClassification.AMBIGUOUS_PROCESS,
                None,
                "Win32_Process",
                f"process or ownership discovery failed ({type(exc).__name__})",
            ),
        )
    return tuple(item.evidence() for item in assessments if item.blocking)
