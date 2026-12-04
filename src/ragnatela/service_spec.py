"""Generate, but never install, platform service specifications."""

from __future__ import annotations

from html import escape
from pathlib import Path


def windows_task_xml(*, executable: Path, state_root: Path, principal_id: str | None = None) -> str:
    if principal_id in {"S-1-5-18", "S-1-5-19", "S-1-5-20"}:
        raise ValueError("LocalSystem and built-in service identities are not dedicated least-privilege users")
    if not principal_id or not principal_id.startswith("S-1-5-21-"):
        raise ValueError("a dedicated Windows user-account SID is required")
    executable = Path(executable)
    state_root = Path(state_root)
    if not executable.is_absolute() or not state_root.is_absolute():
        raise ValueError("executable and state root must be absolute")
    command = escape(str(executable.resolve()))
    root = escape(str(state_root.resolve()))
    account = escape(principal_id)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>RAGNATELA read-only collector; credentials supplied to the dedicated identity outside XML</Description></RegistrationInfo>
  <Triggers><BootTrigger><Enabled>true</Enabled><Delay>PT30S</Delay></BootTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{account}</UserId><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit><StartWhenAvailable>true</StartWhenAvailable>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <WakeToRun>false</WakeToRun><AllowHardTerminate>false</AllowHardTerminate>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{command}</Command><Arguments>observatory-run --state-root &quot;{root}&quot;</Arguments>
      <WorkingDirectory>{root}</WorkingDirectory></Exec>
  </Actions>
</Task>
"""


def linux_systemd_unit(*, executable: Path, state_root: Path) -> str:
    command = str(Path(executable).resolve())
    root = str(Path(state_root).resolve())
    return f"""[Unit]
Description=RAGNATELA read-only market research collector
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={command} observatory-run
Environment=RAGNATELA_STATE_ROOT={root}
Restart=on-failure
RestartSec=30
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
"""


__all__ = ["linux_systemd_unit", "windows_task_xml"]
