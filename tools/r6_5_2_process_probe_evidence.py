"""Reproduce the R6.5.1 self-matching CIM probe without starting a collector."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def main() -> int:
    python_pid = os.getpid()
    script = (
        "$p=Get-CimInstance Win32_Process | Where-Object {"
        f"$_.ProcessId -ne {python_pid} -and $_.CommandLine -match 'ragnatela' -and "
        "$_.CommandLine -match '(observatory-run|qualification-run|live-ab-run)' };"
        "$p | ForEach-Object { [pscustomobject]@{"
        "ProcessId=[int]$_.ProcessId;ParentProcessId=[int]$_.ParentProcessId;"
        "CreationTime=if($_.CreationDate){$_.CreationDate.ToUniversalTime().ToString('o')}else{$null};"
        "Name=$_.Name;ExecutablePath=$_.ExecutablePath;CommandLine=$_.CommandLine} } | "
        "ConvertTo-Json -Compress"
    )
    powershell = (
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    completed = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    matches = json.loads(completed.stdout or "[]")
    if isinstance(matches, dict):
        matches = [matches]
    print(
        json.dumps(
            {
                "python_runner_pid": python_pid,
                "python_parent_pid": os.getppid(),
                "legacy_matches": matches,
                "network_activity": "NONE",
                "credential_access": "NONE",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
