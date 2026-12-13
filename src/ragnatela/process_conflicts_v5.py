"""Versioned host identity policy, independent of transport and ownership writes."""

from __future__ import annotations

import ntpath
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from ragnatela.process_conflicts import (
    ProcessAssessment,
    ProcessClassification,
    ProcessRecord,
    _same_root,
    _sqlite_assessment,
)
from ragnatela.process_conflicts_v4 import (
    _COLLECTORS,
    _PS_CONSOLE,
    _PYTHON,
    R653_COMMAND,
    RuntimeIdentity,
    _absolute_image,
    _invocation,
    _metadata,
    _name,
    _parent,
    _python_entry_index,
    _same_image,
    _self_chain,
    _windows_argv,
)
from ragnatela.windows_process_discovery import DiscoverySnapshot, _capable, discover_windows_v5

R654_COMMAND = "r6-5-4-live-ab-run"
R655_COMMAND = "r6-5-5-live-ab-run"
R655_V7_COMMAND = "r6-5-5-v7-live-ab-run"
WINDOWS_HOST_POLICY_V5 = "RECONCILED_WINDOWS_DISCOVERY_EXACT_PYTHON_AND_SQLITE_OWNERSHIP_V5"
_V5_COLLECTORS = _COLLECTORS | {R654_COMMAND, R655_COMMAND, R655_V7_COMMAND}
_V5_SHELL = re.compile(
    _PS_CONSOLE.pattern.replace(
        R653_COMMAND, f"{R653_COMMAND}|{R654_COMMAND}|{R655_COMMAND}|{R655_V7_COMMAND}"
    )
)
_MODULE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*")
_AMBIGUOUS = ProcessClassification.AMBIGUOUS_PROCESS


def _parse(argv, command_line):
    return _invocation(argv, command_line, collectors=_V5_COLLECTORS, shell_pattern=_V5_SHELL)


def _venv_home(redirector: str) -> str:
    config = Path(redirector).parent.parent / "pyvenv.cfg"
    with config.open("rb") as source:
        raw = source.read(8193)
    if len(raw) > 8192:
        raise ValueError("virtual-environment metadata is oversized")
    homes = [
        value.strip()
        for line in raw.decode("utf-8-sig").splitlines()
        for key, separator, value in (line.partition("="),)
        if separator and key.strip().casefold() == "home"
    ]
    if len(homes) != 1 or not _absolute_image(homes[0]):
        raise ValueError("virtual-environment base home is missing or ambiguous")
    return homes[0]


def _visible_ancestry(row: ProcessRecord, rows: dict[int, ProcessRecord]) -> None:
    visited = {row.process_id}
    while parent := rows.get(row.parent_process_id or 0):
        if parent.process_id in visited:
            raise ValueError("visible process ancestry is cyclic")
        if parent.creation_time and row.creation_time and parent.creation_time > row.creation_time:
            raise ValueError("visible parent creation follows its child")
        visited.add(parent.process_id)
        row = parent


def _external_argv(
    row: ProcessRecord,
    rows: dict[int, ProcessRecord],
    sessions: dict[int, int],
    read_home: Callable[[str], str],
) -> tuple[tuple[str, ...], bool]:
    argv = _windows_argv(row.command_line or "")
    if not (
        argv
        and row.executable_path
        and _name(row.executable_path) in _PYTHON
        and _absolute_image(argv[0])
        and not _same_image(argv[0], row.executable_path)
    ):
        return _metadata(row), False

    _visible_ancestry(row, rows)
    parent = _parent(row, rows, {row.process_id})
    parent_image = parent.executable_path or ""
    alias = argv[0]
    if (
        not _same_image(alias, parent_image)
        or _name(parent_image) not in _PYTHON
        or ntpath.basename(ntpath.dirname(parent_image)).casefold() != "scripts"
        or row.process_id not in sessions
        or sessions.get(parent.process_id) != sessions[row.process_id]
        or _metadata(parent)[1:] != argv[1:]
    ):
        raise ValueError("external Python redirector image, session or argument vector not corroborated")
    # Do not treat any arbitrary Python-looking parent as a redirector. Its
    # own adjacent venv metadata must designate the worker's physical image.
    expected = ntpath.join(read_home(parent_image), ntpath.basename(parent_image))
    if not _same_image(expected, row.executable_path):
        raise ValueError("external Python base image disagrees with virtual-environment home")
    return _metadata(row, redirector_argv0=alias), True


def _described_python_entry(argv: tuple[str, ...]) -> bool:
    """Recognize structured application entry points, not arbitrary code input."""
    index = _python_entry_index(argv)
    if index >= len(argv):
        return False
    head = argv[index]
    if head == "-m" and len(argv) > index + 1:
        module = argv[index + 1]
        valid = bool(_MODULE.fullmatch(module)) and module.split(".")[0].casefold() != "ragnatela"
        arguments = argv[index + 2 :]
    else:
        base = ntpath.basename(head).casefold()
        components = ntpath.normcase(ntpath.normpath(head)).split("\\")
        valid = (
            _absolute_image(head)
            and base.endswith((".py", ".pyw"))
            and base not in {"ragnatela.py", "__main__.py", "cli.py"}
            and "ragnatela" not in components
        )
        arguments = argv[index + 1 :]
    if not valid:
        return False
    # An explicit/abbreviated root binding is unresolved on a command we did
    # not recognize as a collector; do not grant a non-collector verdict.
    for token in arguments:
        flag = token.split("=", 1)[0].casefold()
        if len(flag) > 2 and flag.startswith("--") and "--state-root".startswith(flag):
            return False
    return True


def classify_conflicts_v5(
    *,
    run_id: str,
    state_root: Path,
    snapshot: DiscoverySnapshot,
    current_pid: int,
    runtime: RuntimeIdentity,
    now: datetime,
    read_venv_home: Callable[[str], str] = _venv_home,
    expected_command: str = R654_COMMAND,
    parse: Callable = _parse,
) -> tuple[ProcessAssessment, ...]:
    """Classify attested rows; a missing, changed or inaccessible identity blocks."""
    target = state_root.resolve()
    rows = {row.process_id: row for row in snapshot.rows}
    out = [ProcessAssessment(_AMBIGUOUS, None, "WindowsProcessDiscovery", issue) for issue in snapshot.issues]
    if len(rows) != len(snapshot.rows):
        out.append(ProcessAssessment(_AMBIGUOUS, None, "WindowsProcessDiscovery", "duplicate PID evidence"))
    owner = _sqlite_assessment(target, now=now, process_by_pid=rows)
    if owner is not None:
        out.append(owner)
    if snapshot.issues or len(rows) != len(snapshot.rows):
        return tuple(out)
    current = rows.get(current_pid)
    self_name = current.name if current else None
    try:
        if current:
            _visible_ancestry(current, rows)
        helpers = _self_chain(
            rows, current_pid, runtime, run_id, target, expected_command=expected_command, parse=parse
        )
    except (OSError, ValueError) as exc:
        helpers = set()
        out.append(ProcessAssessment(_AMBIGUOUS, current_pid, self_name, str(exc)))
    else:
        out.append(
            ProcessAssessment(
                ProcessClassification.SELF_RUNNER, current_pid, self_name, "verified V5 launch chain"
            )
        )
    for row in snapshot.rows:
        pid = row.process_id
        if pid == current_pid or not _capable(row.name, row.executable_path):
            continue
        if pid in helpers:
            out.append(
                ProcessAssessment(
                    ProcessClassification.LAUNCHER_HELPER, pid, row.name, "verified launch link"
                )
            )
            continue
        try:
            argv, redirected = _external_argv(row, rows, snapshot.sessions, read_venv_home)
            call = parse(argv, row.command_line or "")
            if call is None:
                if _name(row.executable_path or "") not in _PYTHON:
                    continue
                if not _described_python_entry(argv):
                    raise ValueError("Python application entry or state-root intent is unresolved")
                if not redirected:
                    _visible_ancestry(row, rows)
                    parent = _parent(row, rows, {pid})
                    if not _absolute_image(parent.executable_path or ""):
                        raise ValueError("external Python parent image is unavailable")
                if owner is not None and owner.blocking and owner.process_id == pid:
                    continue
                reason = (
                    "verified external Python redirector with structured non-collector entry"
                    if redirected
                    else ("image and structured Python entry present no collector or state-root binding")
                )
                out.append(
                    ProcessAssessment(ProcessClassification.VERIFIED_NON_COLLECTOR, pid, row.name, reason)
                )
                continue
            if call.state_root is None:
                raise ValueError("collector command lacks one explicit absolute state root")
            same = _same_root(call.state_root, target)
        except ValueError as exc:
            out.append(ProcessAssessment(_AMBIGUOUS, pid, row.name, str(exc)))
            continue
        except OSError:
            out.append(
                ProcessAssessment(
                    _AMBIGUOUS, pid, row.name, "required executable or root evidence unreadable"
                )
            )
            continue
        out.append(
            ProcessAssessment(
                ProcessClassification.INDEPENDENT_COLLECTOR
                if same
                else ProcessClassification.DIFFERENT_ROOT_COLLECTOR,
                pid,
                row.name,
                "collector command binds the target root" if same else "collector binds another root",
                str(call.state_root),
            )
        )
    return tuple(out)


def audit_conflicts_v5(
    run_id: str,
    state_root: Path,
    *,
    discovery: Callable[[], DiscoverySnapshot] = discover_windows_v5,
    expected_command: str = R654_COMMAND,
) -> tuple[tuple[str, ...], dict[str, object]]:
    """Return safe blocker text and backend provenance, never raw command lines."""
    try:
        snapshot = discovery()
        findings = classify_conflicts_v5(
            run_id=run_id,
            state_root=state_root,
            snapshot=snapshot,
            current_pid=os.getpid(),
            runtime=RuntimeIdentity.current(),
            now=datetime.now(UTC),
            expected_command=expected_command,
        )
    except Exception as exc:  # noqa: BLE001 - process/ownership uncertainty cannot authorize
        return (f"AMBIGUOUS_PROCESS:UNKNOWN:WindowsProcessDiscovery:{type(exc).__name__}",), {}
    return tuple(item.evidence() for item in findings if item.blocking), {
        "attempts": snapshot.attempts,
        "identity_sources_by_pid": {str(k): v for k, v in sorted(snapshot.sources.items())},
    }
