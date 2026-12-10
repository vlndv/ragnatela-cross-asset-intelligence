"""V5 read-only Windows discovery and cross-backend identity reconciliation."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes as w
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ragnatela.process_conflicts import _PROCESS_CAPABLE_NAMES, ProcessRecord
from ragnatela.process_conflicts_v4 import _name, _same_image, _windows_argv

_NAMESPACE = "root/cimv2"
_POWERSHELL_DIR = Path("System32", "WindowsPowerShell", "v1.0", "powershell.exe")
_ACCESS_DENIED = 23
_UNAVAILABLE = 24
_TH32CS_SNAPPROCESS = 2
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_NO_MORE_FILES = 18
_MAX_RESPONSE_CHARS = 8_000_000
_FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=UTC)
_FILETIME_UNIX_OFFSET = 116_444_736_000_000_000


class DiscoveryError(RuntimeError):
    """Unsafe discovery result. Only a typed provider failure permits fallback."""


class ProviderUnavailable(DiscoveryError):
    def __init__(self, condition: str) -> None:
        self.condition = (
            condition if condition in {"ACCESS_DENIED", "PROVIDER_UNAVAILABLE"} else "UNCLASSIFIED"
        )
        super().__init__(self.condition)


@dataclass(frozen=True, slots=True)
class NativeRecord:
    pid: int
    parent: int
    name: str
    created_ticks: int | None = None
    image: str | None = None
    session: int | None = None

    @property
    def created(self) -> datetime | None:
        return (
            _FILETIME_EPOCH + timedelta(microseconds=self.created_ticks // 10)
            if self.created_ticks is not None
            else None
        )


@dataclass(frozen=True, slots=True)
class DiscoverySnapshot:
    rows: tuple[ProcessRecord, ...]
    sessions: dict[int, int]
    sources: dict[int, str]
    attempts: tuple[str, ...]
    issues: tuple[str, ...]


def _capable(name: str | None, image: str | None = None) -> bool:
    return bool({_name(name or ""), _name(image or "")} & _PROCESS_CAPABLE_NAMES)


def _provider(backend: str) -> tuple[ProcessRecord, ...]:
    if os.name != "nt":
        raise DiscoveryError("Windows process discovery is required")
    # Commands, namespace and fields are constants, with no caller text interpolation.
    properties = "ProcessId,ParentProcessId,Name,CreationDate,ExecutablePath,CommandLine"
    if backend == "CIM":
        query = f"Get-CimInstance -Namespace '{_NAMESPACE}' -ClassName Win32_Process -Property {properties} -ErrorAction Stop"
        date = "$_.CreationDate"
    elif backend == "WMI":
        query = rf"Get-WmiObject -Namespace 'root\cimv2' -Class Win32_Process -Property {properties} -ErrorAction Stop"
        date = "[System.Management.ManagementDateTimeConverter]::ToDateTime($_.CreationDate)"
    else:
        raise DiscoveryError("unsupported provider")
    script = (
        "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); try { "
        f"$rows=@({query} | ForEach-Object {{ [pscustomobject]@{{ "
        "ProcessId=[int]$_.ProcessId; ParentProcessId=[int]$_.ParentProcessId; Name=$_.Name; "
        f"CreationTime=if($_.CreationDate){{({date}).ToUniversalTime().ToString('o')}}else{{$null}}; "
        "ExecutablePath=$_.ExecutablePath; CommandLine=$_.CommandLine } }); "
        "ConvertTo-Json -InputObject $rows -Compress "
        "} catch { "
        "$code='{0:X8}' -f $_.Exception.HResult; $id=$_.FullyQualifiedErrorId; "
        "$status=[string]$_.Exception.ErrorCode; "
        "if($code -in '80041003','80070005' -or $id -match '80041003|80070005' "
        "-or $status -eq 'AccessDenied' -or $_.CategoryInfo.Category -eq 'PermissionDenied'){exit 23}; "
        "if($code -in '8004100E','80041010','80041011','80041013','800706BA' "
        "-or $id -match '8004100E|80041010|80041011|80041013|800706BA|CommandNotFoundException' "
        "-or $status -in 'InvalidNamespace','InvalidClass','ProviderNotFound','ProviderLoadFailure'){exit 24}; "
        "exit 25 }"
    )
    system = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    if not system.is_absolute():
        raise DiscoveryError("Windows system root is not absolute")
    executable = str(system / _POWERSHELL_DIR)
    arguments = [executable, "-NoProfile", "-NonInteractive", "-Command", script]
    with subprocess.Popen(  # nosec B603
        arguments,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="strict",
    ) as child:
        try:
            stdout, _ = child.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            # This is our own newly created, bounded discovery helper only.
            child.kill()
            child.communicate()
            raise DiscoveryError("Win32_Process helper exceeded its timeout") from None
        code, helper_pid = child.returncode, child.pid
    if code == _ACCESS_DENIED:
        raise ProviderUnavailable("ACCESS_DENIED")
    if code == _UNAVAILABLE:
        raise ProviderUnavailable("PROVIDER_UNAVAILABLE")
    if code:
        raise DiscoveryError("Win32_Process failed outside the approved fallback conditions")
    rows = _parse_provider(stdout)
    helpers = [row for row in rows if row.process_id == helper_pid]
    if helpers:
        if len(helpers) != 1:
            raise DiscoveryError("duplicate record for discovery helper")
        helper = helpers[0]
        argv = _windows_argv(helper.command_line or "")
        if not (
            helper.parent_process_id == os.getpid()
            and _same_image(helper.executable_path or "", executable)
            and argv
            and argv[1:] == tuple(arguments[1:])
        ):
            raise DiscoveryError("discovery helper identity could not be reconciled")
    # Only the exact fixed-command process we spawned and waited for can be
    # absent from the outer native snapshots without being an unexplained exit.
    return tuple(row for row in rows if row.process_id != helper_pid)


def _parse_provider(output: str) -> tuple[ProcessRecord, ...]:
    if len(output) > _MAX_RESPONSE_CHARS:
        raise DiscoveryError("Win32_Process response exceeded evidence limit")
    records = json.loads(output)
    if not isinstance(records, list) or not records:
        raise DiscoveryError("Win32_Process did not return a nonempty process list")
    rows = []
    for item in records:
        required = {"ProcessId", "ParentProcessId", "CreationTime", "Name", "ExecutablePath", "CommandLine"}
        if not isinstance(item, dict) or set(item) != required:
            raise DiscoveryError("malformed Win32_Process record")
        pid, parent = item["ProcessId"], item["ParentProcessId"]
        if type(pid) is not int or type(parent) is not int or min(pid, parent) < 0:
            raise DiscoveryError("malformed Win32_Process PID or parent")
        name, path, command, date = (
            item[k] for k in ("Name", "ExecutablePath", "CommandLine", "CreationTime")
        )
        if (
            not isinstance(name, str)
            or not name
            or any(val is not None and not isinstance(val, str) for val in (path, command, date))
        ):
            raise DiscoveryError("malformed Win32_Process identity fields")
        created = datetime.fromisoformat(date) if date else None
        if created is not None and created.utcoffset() is None:
            raise DiscoveryError("Win32_Process creation time lacks UTC offset")
        rows.append(ProcessRecord(pid, parent, created, name, path, command))
    return tuple(rows)


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("usage", w.DWORD),
        ("pid", w.DWORD),
        ("heap", ctypes.c_size_t),
        ("module", w.DWORD),
        ("threads", w.DWORD),
        ("ppid", w.DWORD),
        ("priority", w.LONG),
        ("flags", w.DWORD),
        ("name", w.WCHAR * 260),
    ]


def _functions():
    kernel = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)

    def bind(name, result, *args):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args
        return fn

    return (
        bind("CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD),
        bind("Process32FirstW", w.BOOL, w.HANDLE, ctypes.POINTER(_ProcessEntry)),
        bind("Process32NextW", w.BOOL, w.HANDLE, ctypes.POINTER(_ProcessEntry)),
        bind("CloseHandle", w.BOOL, w.HANDLE),
        bind("OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD),
        bind("QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)),
        bind("GetProcessTimes", w.BOOL, w.HANDLE, *([ctypes.POINTER(w.FILETIME)] * 4)),
        bind("ProcessIdToSessionId", w.BOOL, w.DWORD, ctypes.POINTER(w.DWORD)),
    )


def native_processes() -> tuple[NativeRecord, ...]:
    """Documented APIs only. External command lines are not available from this backend."""
    if os.name != "nt":
        raise DiscoveryError("Windows process discovery is required")
    snapshot, first, next_, close, open_, image, times, get_session = _functions()
    handle = snapshot(_TH32CS_SNAPPROCESS, 0)
    if handle in {None, ctypes.c_void_p(-1).value}:
        raise DiscoveryError("Toolhelp process enumeration failed")
    observed_ticks = time.time_ns() // 100 + _FILETIME_UNIX_OFFSET
    names = []
    try:
        item = _ProcessEntry()
        item.size = ctypes.sizeof(item)
        if not first(handle, ctypes.byref(item)):
            raise DiscoveryError("Toolhelp returned no process records")
        while True:
            names.append((int(item.pid), int(item.ppid), str(item.name)))
            if not next_(handle, ctypes.byref(item)):
                if ctypes.get_last_error() != _ERROR_NO_MORE_FILES:
                    raise DiscoveryError("Toolhelp process enumeration ended unexpectedly")
                break
    finally:
        close(handle)
    relevant = {pid for pid, _, name in names if _capable(name)}
    # One non-collector parent per capable process suffices for the V4/V5
    # boundary-shell link. Other capable ancestors are already included.
    relevant |= {parent for pid, parent, _ in names if pid in relevant}
    records = []
    for pid, parent, name in names:
        created = path = session = None
        if pid in relevant and pid > 0:
            handle = open_(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if handle:
                try:
                    dates = [w.FILETIME() for _ in range(4)]
                    if times(handle, *(ctypes.byref(d) for d in dates)):
                        stamp = dates[0]
                        ticks = (stamp.dwHighDateTime << 32) | stamp.dwLowDateTime
                        # A PID opened after enumeration must still describe
                        # an object old enough to have been in the snapshot.
                        if 0 < ticks <= observed_ticks:
                            created = ticks
                    size = w.DWORD(32768)
                    buffer = ctypes.create_unicode_buffer(size.value)
                    if image(handle, 0, buffer, ctypes.byref(size)):
                        path = buffer.value
                    raw_session = w.DWORD()
                    if get_session(pid, ctypes.byref(raw_session)):
                        session = raw_session.value
                finally:
                    close(handle)
        records.append(NativeRecord(pid, parent, name, created, path, session))
    return tuple(records)


def _index(rows, get_pid, label):
    by_pid = {get_pid(r): r for r in rows}
    if not by_pid or len(by_pid) != len(rows):
        raise DiscoveryError(f"{label} process table is empty or contains duplicate PID records")
    return by_pid


def _reconcile(
    provider: Sequence[ProcessRecord] | None,
    before: Sequence[NativeRecord],
    after: Sequence[NativeRecord],
    backend: str,
    attempts: tuple[str, ...],
) -> DiscoverySnapshot:
    old = _index(before, lambda r: r.pid, "first native")
    new = _index(after, lambda r: r.pid, "second native")
    supplied = _index(provider, lambda r: r.process_id, backend) if provider is not None else {}
    relevant = {r.pid for r in (*before, *after) if _capable(r.name, r.image)}
    relevant |= {p.process_id for p in supplied.values() if _capable(p.name, p.executable_path)}
    relevant |= {r.parent for r in (*before, *after) if r.pid in relevant and r.parent > 0}
    warnings = []
    rows = []
    sessions = {}
    sources = {}
    for pid in sorted(relevant):
        a, b, p = old.get(pid), new.get(pid), supplied.get(pid)
        if not a or not b:
            warnings.append(f"PID {pid}: relevant process entered or exited during native inspection")
            continue
        if a.created_ticks is None or b.created_ticks is None or not a.image or not b.image:
            warnings.append(f"PID {pid}: required native creation time or executable path unavailable")
            continue
        if (
            a.created_ticks != b.created_ticks
            or a.parent != b.parent
            or a.session != b.session
            or _name(a.name) != _name(b.name)
            or not _same_image(a.image, b.image)
        ):
            warnings.append(f"PID {pid}: native identity changed or PID was reused")
            continue
        relevant_command = _capable(a.name, a.image) or (
            p is not None and _capable(p.name, p.executable_path)
        )
        if relevant_command:
            if not p or not p.command_line or not p.executable_path or not p.creation_time:
                warnings.append(
                    f"PID {pid}: required provider executable, creation time or command line unavailable"
                )
            elif (
                p.parent_process_id != a.parent
                or p.creation_time != a.created
                or not _same_image(p.executable_path, a.image)
                or _name(p.name or "") != _name(a.name)
            ):
                warnings.append(f"PID {pid}: provider and native identities disagree")
            elif len(p.command_line) > 32767 or "\0" in p.command_line:
                warnings.append(f"PID {pid}: provider command line is invalid or truncated")
        if a.session is not None:
            sessions[pid] = a.session
        sources[pid] = (
            f"TOOLHELP_QUERY_LIMITED+{backend}" if relevant_command and p else "TOOLHELP_QUERY_LIMITED"
        )
        rows.append(ProcessRecord(pid, a.parent, a.created, a.name, a.image, p.command_line if p else None))
    if provider is None:
        warnings.insert(0, "no supported Win32_Process backend supplied external command lines")
    return DiscoverySnapshot(tuple(rows), sessions, sources, attempts, tuple(warnings))


def discover_windows_v5(
    *,
    provider: Callable[[str], Sequence[ProcessRecord]] = _provider,
    native: Callable[[], Sequence[NativeRecord]] = native_processes,
) -> DiscoverySnapshot:
    attempts = []
    # Bracket the provider query so a helper that exists solely to run the
    # query can be authoritatively identified as a short-lived child.
    first = tuple(native())
    for backend in ("CIM", "WMI"):
        try:
            supplied = tuple(provider(backend))
        except ProviderUnavailable as exc:
            if exc.condition == "UNCLASSIFIED":
                raise
            attempts.append(f"{backend}:{exc.condition}")
        else:
            attempts.append(f"{backend}:OK")
            break
    else:
        supplied, backend = None, "UNAVAILABLE"
    second = tuple(native())
    return _reconcile(supplied, first, second, backend, tuple(attempts))
