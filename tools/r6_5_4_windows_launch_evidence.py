"""Research-only evidence from our own harmless Windows help invocations.

The version-dependent native command-line diagnostic here is deliberately not
used in production discovery. It never supplies records to the live probe.
"""

from __future__ import annotations

import ctypes as c
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes as w
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ragnatela.process_conflicts import ProcessClassification, ProcessRecord
from ragnatela.process_conflicts_v4 import RuntimeIdentity, _same_image
from ragnatela.process_conflicts_v5 import R654_COMMAND, classify_conflicts_v5
from ragnatela.windows_process_discovery import (
    DiscoverySnapshot,
    _capable,
    discover_windows_v5,
    native_processes,
)

_RUN = "R6-5-4-OFFLINE-LAUNCH-EVIDENCE"


class _UnicodeString(c.Structure):
    _fields_ = [("length", w.USHORT), ("maximum", w.USHORT), ("buffer", c.c_void_p)]


def _diagnostic_command_line(pid: int) -> str:
    """Observe only a help chain that this diagnostic has just started."""
    kernel = c.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
    ntdll = c.WinDLL("ntdll.dll", use_last_error=True, winmode=0x800)
    open_ = kernel.OpenProcess
    open_.argtypes, open_.restype = (w.DWORD, w.BOOL, w.DWORD), w.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = (w.HANDLE,), w.BOOL
    query = ntdll.NtQueryInformationProcess
    query.argtypes = (w.HANDLE, w.ULONG, c.c_void_p, w.ULONG, c.POINTER(w.ULONG))
    query.restype = w.LONG
    handle = open_(0x1000, False, pid)  # query-limited handle, no VM-read rights
    if not handle:
        raise RuntimeError("cannot read our own help-process diagnostics")
    try:
        needed = w.ULONG()
        query(handle, 60, None, 0, c.byref(needed))
        if not c.sizeof(_UnicodeString) <= needed.value <= 131072:
            raise RuntimeError("unexpected command-line diagnostic size")
        data = c.create_string_buffer(needed.value)
        if query(handle, 60, data, c.sizeof(data), c.byref(needed)) < 0:
            raise RuntimeError("command-line diagnostic failed for own help chain")
        value = _UnicodeString.from_buffer_copy(data)
        lo = c.addressof(data)
        if (
            not value.buffer
            or value.length % 2
            or not lo <= value.buffer <= value.buffer + value.length <= lo + c.sizeof(data)
        ):
            raise RuntimeError("invalid command-line diagnostic buffer")
        return c.wstring_at(value.buffer, value.length // 2)
    finally:
        close(handle)


def _sample(prefix: tuple[str, ...], root: Path, runtime: RuntimeIdentity) -> dict[str, object]:
    args = (R654_COMMAND, "--run-id", _RUN, "--state-root", str(root), "--help")
    command = (*prefix, *args)
    with subprocess.Popen(  # nosec B603
        command,
        env=dict(os.environ, PYTHONPROFILEIMPORTTIME="1", PYTHONDONTWRITEBYTECODE="1"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        try:
            for attempt in range(30):
                table = {r.pid: r for r in native_processes()}
                chain = {child.pid}
                while descendants := {
                    p for p, row in table.items() if row.parent in chain and p not in chain
                }:
                    chain.update(descendants)
                chain = {p for p in chain if p in table and _capable(table[p].name)}
                if len(chain) == (3 if len(prefix) == 1 else 2):
                    break
                time.sleep(0.02)
            else:
                raise RuntimeError("could not observe the actual installed help launch chain")
            visible = chain | {table[p].parent for p in chain}
            observed = {p: _diagnostic_command_line(p) for p in chain}
            later = {r.pid: r for r in native_processes() if r.pid in visible}
            if any(p not in later or p not in table or table[p] != later[p] for p in visible):
                raise RuntimeError("diagnostic identity changed between help observations")
        finally:
            try:
                stdout, _ = child.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                raise RuntimeError("own help process did not finish within timeout") from None
    if child.returncode or b"usage: ragnatela r6-5-4-live-ab-run" not in stdout or root.exists():
        raise RuntimeError("help failed or unexpectedly created the scratch state")
    candidates = [p for p in chain if _same_image(table[p].image or "", runtime.base_executable)]
    if len(candidates) != 1:
        raise RuntimeError("help chain does not contain exactly one verified base interpreter")
    worker = candidates[0]
    rows = tuple(
        ProcessRecord(p, table[p].parent, table[p].created, table[p].name, table[p].image, observed.get(p))
        for p in visible
    )
    tail = (prefix[0], *args) if len(prefix) == 1 else (*prefix[1:], *args)
    outcome = classify_conflicts_v5(
        run_id=_RUN,
        state_root=root,
        current_pid=worker,
        now=datetime.now(UTC),
        runtime=RuntimeIdentity(runtime.executable, runtime.base_executable, tail),
        snapshot=DiscoverySnapshot(rows, {}, {}, (), ()),
    )
    verdict = {r.process_id: r.classification for r in outcome}
    # The outer audit interpreter has no collector role and is intentionally
    # outside the assertions for the observed CLI chain.
    expected = {
        p: ProcessClassification.SELF_RUNNER if p == worker else ProcessClassification.LAUNCHER_HELPER
        for p in chain
    }
    if any(verdict.get(p) != want for p, want in expected.items()):
        problems = [r.evidence() for r in outcome if r.process_id in chain and r.blocking]
        raise RuntimeError(f"installed help chain did not attest: {problems}")
    return {
        "method": "installed console" if len(prefix) == 1 else "package module",
        "exit": child.returncode,
        "verified_chain": [
            {
                "pid": p,
                "parent": table[p].parent,
                "created_utc": table[p].created.isoformat(),
                "image_name": table[p].name,
                "classification": verdict[p],
            }
            for p in sorted(chain, key=lambda p: table[p].created_ticks)
        ],
        "scratch_state_created": root.exists(),
    }


def main() -> None:
    if os.name != "nt":
        raise RuntimeError("requires Windows and an existing isolated wheel install")
    runtime = RuntimeIdentity.current()
    if runtime.executable == runtime.base_executable:
        raise RuntimeError("run in the wheel-install test virtual environment")
    backend = discover_windows_v5()
    with TemporaryDirectory(prefix="r654-help-only-") as scratch:
        root = Path(scratch) / "absent synthetic state"
        print(
            json.dumps(
                {
                    "utc": datetime.now(UTC).isoformat(),
                    "python": sys.version.split()[0],
                    "supported_discovery": {
                        "attempts": backend.attempts,
                        "source_kinds": sorted(set(backend.sources.values())),
                        "verified_native_rows": len(backend.rows),
                        "missing_or_inconsistent_rows": len(backend.issues),
                        "required_identity_complete": not backend.issues,
                    },
                    "diagnostic_only": True,
                    "help_results": [
                        _sample((str(Path(runtime.executable).with_name("ragnatela.exe")),), root, runtime),
                        _sample((runtime.executable, "-m", "ragnatela"), root, runtime),
                    ],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
