"""Qualify installed Windows CLI launch shapes without opening a live runner or receipt."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ragnatela.process_conflicts import ProcessClassification, classify_conflicts, discover_windows_processes
from ragnatela.process_conflicts_v4 import (
    R653_COMMAND,
    RuntimeIdentity,
    _windows_argv,
    classify_conflicts_v4,
)

RUN = "R6-5-3-OFFLINE-WINDOWS-LAUNCH-QUALIFICATION"


def _sample(prefix: tuple[str, ...], root: Path, runtime: RuntimeIdentity) -> dict[str, object]:
    # --help exits inside argparse. There is no receipt path, evidence root or credential access point.
    command = (*prefix, R653_COMMAND, "--run-id", RUN, "--state-root", str(root), "--help")
    env = dict(os.environ, PYTHONPROFILEIMPORTTIME="1")
    process = subprocess.Popen(  # nosec B603 - fixed CLI forms for argparse --help only
        command,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        rows = discover_windows_processes()
    finally:
        stdout, _ = process.communicate(timeout=20)
    if process.returncode or b"usage: ragnatela r6-5-3-live-ab-run" not in stdout or root.exists():
        raise RuntimeError("help did not exit normally without creating state")
    depths = {process.pid: 0}
    while True:
        found = {
            row.process_id: depths[row.parent_process_id] + 1
            for row in rows
            if row.parent_process_id in depths and row.process_id not in depths
        }
        if not found:
            break
        depths.update(found)
    chain = sorted(
        (
            row
            for row in rows
            if row.process_id in depths
            and row.command_line
            and all(value in _windows_argv(row.command_line) for value in (R653_COMMAND, RUN, "--help"))
        ),
        key=lambda row: depths[row.process_id],
    )
    if len(chain) < 2:
        raise RuntimeError("Windows snapshot did not capture the launcher and its interpreter")
    leaf = chain[-1]
    runtime_args = (prefix[-1], *command[len(prefix) :]) if len(prefix) == 1 else command[1:]
    now = datetime.now(UTC)
    findings = classify_conflicts_v4(
        run_id=RUN,
        state_root=root,
        processes=rows,
        current_pid=leaf.process_id,
        runtime=replace(runtime, original_args=runtime_args),
        now=now,
    )
    display = {item.process_id: item.classification for item in findings}
    if display.get(leaf.process_id) != ProcessClassification.SELF_RUNNER or any(
        display.get(row.process_id) != ProcessClassification.LAUNCHER_HELPER for row in chain[:-1]
    ):
        related = {row.process_id for row in chain}
        problems = ", ".join(
            item.evidence() for item in findings if item.blocking and item.process_id in related
        )
        raise RuntimeError(f"V4 did not attest the actual CLI launch chain: {problems}")
    legacy_rows = tuple(
        replace(row, command_line=row.command_line.replace(R653_COMMAND, "r6-5-2-live-ab-run"))
        if row in chain and row.command_line
        else row
        for row in rows
    )
    prior = classify_conflicts(
        run_id=RUN,
        state_root=root,
        processes=legacy_rows,
        current_pid=leaf.process_id,
        now=now,
    )
    legacy = {item.process_id: item.classification for item in prior}
    if legacy.get(leaf.process_id) != ProcessClassification.AMBIGUOUS_PROCESS or (
        len(prefix) == 1 and legacy.get(chain[0].process_id) != ProcessClassification.INDEPENDENT_COLLECTOR
    ):
        raise RuntimeError("V3 failure was not reproduced for the sampled launch")
    return {
        "exit": process.returncode,
        "observed_windows_chain": [
            {
                "image": row.name,
                "depth": depths[row.process_id],
                "v3_replay": legacy.get(row.process_id),
                "v4": display.get(row.process_id),
            }
            for row in chain
        ],
        "other_snapshot_blockers": [
            {"image": item.name, "classification": item.classification, "reason": item.reason}
            for item in findings
            if item.blocking
        ],
        "state_created": root.exists(),
    }


def main() -> None:
    if os.name != "nt":
        raise RuntimeError("This qualification requires an actual Windows process table")
    runtime = RuntimeIdentity.current()
    if runtime.executable == runtime.base_executable:
        raise RuntimeError("Run this diagnostic in the Windows wheel-install test virtual environment")
    python = runtime.executable
    console = str(Path(python).with_name("ragnatela.exe"))
    with TemporaryDirectory(prefix="r653-launch-help-") as scratch:
        root = Path(scratch) / "state has spaces"
        print(
            json.dumps(
                {
                    "python": sys.version.split()[0],
                    "installed_console_help": _sample((console,), root, runtime),
                    "documented_module_help": _sample((python, "-m", "ragnatela"), root, runtime),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
