"""Windows-observed launch provenance around the existing mandatory classifier."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes as w
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha1, sha256
from pathlib import Path
from typing import TYPE_CHECKING

from ragnatela import windows_process_discovery as windows
from ragnatela.process_conflicts import ProcessClassification
from ragnatela.process_conflicts_v4 import RuntimeIdentity, _invocation, _same_image, _windows_argv
from ragnatela.process_conflicts_v5 import _V5_COLLECTORS, _V5_SHELL, R655_V7_COMMAND, classify_conflicts_v5
from ragnatela.r6_5_1_runner import R655V7Protocol, verify_git_candidate

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ragnatela.r6_9_consent import LaunchBinding

COMMAND = "r6-9-preflight"
_SHELL = re.compile(_V5_SHELL.pattern.replace(R655_V7_COMMAND, f"{R655_V7_COMMAND}|{COMMAND}"))
_PID = re.compile(r"^PID (\d+): (.+)$")
_ISSUES = {
    "required native creation time or executable path unavailable": "NATIVE_IDENTITY_INCOMPLETE",
    "native identity changed or PID was reused": "PROCESS_GENERATION_CHANGED",
    "required provider executable, creation time or command line unavailable": "PROVIDER_IDENTITY_INCOMPLETE",
    "provider and native identities disagree": "PROVIDER_NATIVE_DISAGREEMENT",
    "provider command line is invalid or truncated": "PROVIDER_COMMAND_INVALID",
}


@dataclass(frozen=True, slots=True)
class Attestation:
    passed: bool
    reason: str
    provenance: tuple[dict[str, str | int], ...]


def _digest_image(image: str | None) -> str:
    return sha256(os.path.normcase(image or "").encode("utf-8")).hexdigest()


def _parse(argv, command_line):
    return _invocation(argv, command_line, collectors=_V5_COLLECTORS | {COMMAND}, shell_pattern=_SHELL)


def _bind(kernel, name, result, *args):
    call = getattr(kernel, name)
    call.restype, call.argtypes = result, args
    return call


@contextmanager
def retained_generations(before: Sequence[windows.NativeRecord]) -> Iterator[Callable[[int], bool]]:
    """An exit is observable only on a handle that matched the first sample."""
    if os.name != "nt":
        raise OSError("Windows process generations are required")
    k = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
    open_ = _bind(k, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    close = _bind(k, "CloseHandle", w.BOOL, w.HANDLE)
    times = _bind(k, "GetProcessTimes", w.BOOL, w.HANDLE, *([ctypes.POINTER(w.FILETIME)] * 4))
    wait = _bind(k, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
    handles = {}
    try:
        for row in before:
            if row.created_ticks is None:
                continue
            handle = open_(0x00101000, False, row.pid)  # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
            if handle:
                stamps = [w.FILETIME() for _ in range(4)]
                if (
                    times(handle, *(ctypes.byref(stamp) for stamp in stamps))
                    and (stamps[0].dwHighDateTime << 32 | stamps[0].dwLowDateTime) == row.created_ticks
                ):
                    handles[row.pid] = handle
                else:
                    close(handle)
        yield lambda pid: pid in handles and wait(handles[pid], 0) == 0
    finally:
        for handle in handles.values():
            close(handle)


def token_context() -> dict[str, str | int]:
    """Classify the current token and session from Windows, without account names."""
    k = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
    a = ctypes.WinDLL("advapi32.dll", use_last_error=True, winmode=0x800)
    current = _bind(k, "GetCurrentProcess", w.HANDLE)
    close = _bind(k, "CloseHandle", w.BOOL, w.HANDLE)
    session_for = _bind(k, "ProcessIdToSessionId", w.BOOL, w.DWORD, ctypes.POINTER(w.DWORD))
    open_token = _bind(a, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
    get = _bind(
        a, "GetTokenInformation", w.BOOL, w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)
    )
    restricted = _bind(a, "IsTokenRestricted", w.BOOL, w.HANDLE)
    count = _bind(a, "GetSidSubAuthorityCount", ctypes.POINTER(w.BYTE), w.LPVOID)
    authority = _bind(a, "GetSidSubAuthority", ctypes.POINTER(w.DWORD), w.LPVOID, w.DWORD)
    handle = w.HANDLE()
    session = w.DWORD()
    if not session_for(os.getpid(), ctypes.byref(session)) or not open_token(
        current(), 8, ctypes.byref(handle)
    ):
        raise OSError("Windows token or session unavailable")
    try:
        needed = w.DWORD()
        get(handle, 25, None, 0, ctypes.byref(needed))  # TokenIntegrityLevel
        if not 0 < needed.value <= 4096:
            raise OSError("Windows integrity label unavailable")
        buf = ctypes.create_string_buffer(needed.value)
        if not get(handle, 25, buf, len(buf), ctypes.byref(needed)):
            raise OSError("Windows integrity label unavailable")
        sid = ctypes.cast(buf, ctypes.POINTER(w.LPVOID))[0]
        rid = authority(sid, count(sid)[0] - 1)[0]
        elevated = w.DWORD()
        if not get(handle, 20, ctypes.byref(elevated), ctypes.sizeof(elevated), ctypes.byref(needed)):
            raise OSError("Windows elevation label unavailable")
        category = "RESTRICTED" if restricted(handle) else "ELEVATED" if elevated.value else "NON_ELEVATED"
        return {"account_category": category, "integrity": f"RID_{rid}", "session": session.value}
    finally:
        close(handle)


def issue_provenance(
    issue: str,
    before: Mapping[int, windows.NativeRecord],
    after: Mapping[int, windows.NativeRecord],
    exited: Callable[[int], bool],
) -> dict[str, str | int]:
    match = _PID.fullmatch(issue)
    if match is None:
        return {"code": "DISCOVERY_PROVIDER_EVIDENCE_UNAVAILABLE"}
    pid, reason = int(match[1]), match[2]
    left, right = before.get(pid), after.get(pid)
    if reason == "relevant process entered or exited during native inspection":
        if left is not None and right is None:
            code = "VERIFIED_EXIT" if exited(pid) else "DEPARTED_UNVERIFIED"
        elif left is None and right is not None:
            code = "ENTERED_DURING_SNAPSHOT"
        else:
            code = "NO_NATIVE_MEMBERSHIP"
    else:
        code = _ISSUES.get(reason, "UNRESOLVED_PROCESS")
    record: dict[str, str | int] = {"pid": pid, "code": code}
    row = left or right
    if row is not None:
        record["parent_pid"] = row.parent
        if row.created_ticks is not None:
            record["process_creation_ticks"] = row.created_ticks
        if row.image:
            record["image_sha256"] = _digest_image(row.image)
    return record


def attest_launch(binding: LaunchBinding, *, command: str = COMMAND) -> Attestation:
    """Return only sanitized proof. No uncertainty can approve startup."""
    context: dict[str, str | int] = {"account_category": "UNVERIFIED"}
    try:
        context = token_context()
        before = windows.native_processes()
        samples = iter((before,))
        after = ()

        def native():
            nonlocal after
            first = next(samples, None)
            if first is not None:
                return first
            after = windows.native_processes()
            return after

        with retained_generations(before) as exited:
            snapshot = windows.discover_windows_v5(native=native)
            left, right = ({row.pid: row for row in table} for table in (before, after))
            trace = tuple(issue_provenance(issue, left, right, exited) for issue in snapshot.issues)
        attempts = tuple(
            {"backend": value.split(":")[0], "code": value.split(":")[-1], "attempt": index}
            for index, value in enumerate(snapshot.attempts, 1)
        )
        provenance = (context, *attempts, *trace)
        if not any(value.endswith(":OK") for value in snapshot.attempts):
            return Attestation(False, "PROCESS_DISCOVERY_UNAVAILABLE", provenance)
        current = os.getpid()
        findings = classify_conflicts_v5(
            run_id=binding.run_id,
            state_root=binding.state_root,
            snapshot=snapshot,
            current_pid=current,
            runtime=RuntimeIdentity.current(),
            now=datetime.now(UTC),
            expected_command=command,
            parse=_parse,
        )
    except Exception:  # noqa: BLE001 - missing host evidence must remain fail-closed
        return Attestation(False, "PROCESS_DISCOVERY_UNAVAILABLE", (context,))
    by_pid = {row.process_id: row for row in snapshot.rows}
    classifications = []
    for finding in findings:
        if finding.process_id is None:
            continue
        row = by_pid.get(finding.process_id)
        record: dict[str, str | int] = {
            "pid": finding.process_id,
            "classification": finding.classification.value,
        }
        if row is not None and row.creation_time is not None:
            record["created_utc"] = row.creation_time.astimezone(UTC).isoformat()
            record["image_sha256"] = _digest_image(row.executable_path)
            record["parent_pid"] = row.parent_process_id or 0
            parent = by_pid.get(row.parent_process_id or 0)
            if parent and parent.creation_time:
                record["parent_created_utc"] = parent.creation_time.astimezone(UTC).isoformat()
                record["parent_image_sha256"] = _digest_image(parent.executable_path)
        if finding.classification is ProcessClassification.SELF_RUNNER and row and row.command_line:
            invocation = _parse(_windows_argv(row.command_line), row.command_line)
            if invocation:
                record["mode"] = invocation.kind.upper()
            if _same_image(row.executable_path or "", RuntimeIdentity.current().base_executable):
                record["interpreter_sha256"] = _digest_image(row.executable_path)
        classifications.append(record)
    provenance = (*provenance, *classifications)
    if any(f.classification.name in {"INDEPENDENT_COLLECTOR", "SAME_ROOT_ACTIVE_OWNER"} for f in findings):
        return Attestation(False, "OWNERSHIP_CONFLICT", provenance)
    if (
        snapshot.issues
        or any(f.blocking for f in findings)
        or not any(f.classification is ProcessClassification.SELF_RUNNER for f in findings)
        or snapshot.sessions.get(current) != context["session"]
        or context["account_category"] != "NON_ELEVATED"
        or context["integrity"] != "RID_8192"
        or context["session"] == 0
    ):
        return Attestation(False, "PROCESS_IDENTITY_UNRESOLVED", provenance)
    return Attestation(True, "LAUNCHER_ATTESTED", provenance)


def verify_runtime_tree(repository: Path, binding: LaunchBinding) -> str:
    """Bind on-disk runtime source and loaded module origins to the exact Git tree."""
    verify_git_candidate(repository, R655V7Protocol(binding.candidate_commit, binding.candidate_tree))
    git = shutil.which("git")
    if git is None or not Path(git).is_absolute():
        raise OSError("Git executable unavailable")
    records = subprocess.check_output(  # nosec B603 - fixed read-only Git operation and checked SHA
        [git, "ls-tree", "-rz", binding.candidate_commit, "--", "src/ragnatela"],
        cwd=repository,
        timeout=15,
    )
    installed = Path(__file__).resolve().parent
    manifest = {}
    for line in records.split(b"\0"):
        if not line:
            continue
        meta, name = line.split(b"\t")
        relative = Path(name.decode("utf-8")).relative_to("src/ragnatela")
        if relative.suffix != ".py":
            continue
        data = (installed / relative).read_bytes()
        blob = sha1(f"blob {len(data)}\0".encode("ascii") + data, usedforsecurity=False).hexdigest()
        if blob != meta.split()[-1].decode("ascii"):
            raise ValueError("runtime package differs from the bound Git tree")
        manifest[(installed / relative).resolve()] = sha256(data).hexdigest()
    expected = {p.resolve() for p in installed.rglob("*.py")}
    if not manifest or set(manifest) != expected:
        raise ValueError("runtime package source inventory differs from the bound Git tree")
    for name, module in tuple(sys.modules.items()):
        if name == "ragnatela" or name.startswith("ragnatela."):
            origin = getattr(module, "__file__", None)
            if origin is None or Path(origin).resolve() not in manifest:
                raise ValueError("a loaded RAGNATELA module is outside the bound package")
    return sha256("".join(manifest[path] for path in sorted(manifest)).encode("ascii")).hexdigest()
