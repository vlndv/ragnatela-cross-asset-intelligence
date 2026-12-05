"""Generate, but never install, platform service specifications."""

from __future__ import annotations

from html import escape
from pathlib import Path


def windows_task_xml(
    *,
    executable: Path,
    state_root: Path,
    principal_id: str | None = None,
    working_directory: Path | None = None,
) -> str:
    if principal_id in {"S-1-5-18", "S-1-5-19", "S-1-5-20"}:
        raise ValueError("LocalSystem and built-in service identities are not dedicated least-privilege users")
    if not principal_id or not principal_id.startswith("S-1-5-21-"):
        raise ValueError("a dedicated Windows user-account SID is required")
    executable = Path(executable)
    state_root = Path(state_root)
    working_directory = Path(working_directory) if working_directory else executable.parent
    if not all(path.is_absolute() for path in (executable, state_root, working_directory)):
        raise ValueError("executable, state root, and working directory must be absolute")
    command = escape(str(executable.resolve()))
    root = escape(str(state_root.resolve()))
    work = escape(str(working_directory.resolve()))
    account = escape(principal_id)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>RAGNATELA read-only collector; credentials supplied to the dedicated identity outside XML</Description></RegistrationInfo>
  <Triggers />
  <Principals><Principal id="Author"><UserId>{account}</UserId><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
    <ExecutionTimeLimit>PT25H</ExecutionTimeLimit><StartWhenAvailable>false</StartWhenAvailable>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <WakeToRun>false</WakeToRun><AllowHardTerminate>false</AllowHardTerminate>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{command}</Command><Arguments>observatory-run --state-root &quot;{root}&quot;</Arguments>
      <WorkingDirectory>{work}</WorkingDirectory></Exec>
  </Actions>
</Task>
"""


def windows_r6_qualification_task_xml(
    *,
    executable: Path,
    state_root: Path,
    evidence_root: Path,
    authorization_receipt: Path,
    principal_id: str,
    run_id: str,
    candidate_commit: str,
    api_port: int,
    working_directory: Path | None = None,
) -> str:
    """Generate a disabled, demand-start R6 task; this function never registers it."""
    if not run_id or not all(character.isalnum() or character in "-_" for character in run_id):
        raise ValueError("run_id must contain only letters, digits, hyphen, or underscore")
    if len(candidate_commit) != 40 or any(character not in "0123456789abcdef" for character in candidate_commit):
        raise ValueError("candidate_commit must be a lowercase 40-character Git SHA")
    if not 1 <= api_port <= 65535:
        raise ValueError("api_port must be between 1 and 65535")
    paths = tuple(Path(path) for path in (
        executable, state_root, evidence_root, authorization_receipt,
    ))
    work_path = Path(working_directory) if working_directory else paths[0].parent
    if not all(path.is_absolute() for path in (*paths, work_path)):
        raise ValueError("all R6 task paths must be absolute")
    if principal_id in {"S-1-5-18", "S-1-5-19", "S-1-5-20"}:
        raise ValueError("built-in service identities are not permitted")
    if not principal_id.startswith("S-1-5-21-"):
        raise ValueError("a dedicated Windows user-account SID is required")
    command = escape(str(paths[0].resolve()))
    state, evidence, receipt = (str(path.resolve()) for path in paths[1:])
    work = escape(str(work_path.resolve()))
    account = escape(principal_id)
    arguments = escape(
        "r6-qualification-run"
        f" --run-id {run_id} --mode 24h --state-root \"{state}\""
        f" --evidence-root \"{evidence}\" --authorization-receipt \"{receipt}\""
        f" --candidate-commit {candidate_commit} --api-port {api_port} --resume"
    )
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>RAGNATELA R6 authorized 24-hour research qualification; no automatic trigger</Description></RegistrationInfo>
  <Triggers />
  <Principals><Principal id="Author"><UserId>{account}</UserId><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><Enabled>false</Enabled><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <RestartOnFailure><Interval>PT2M</Interval><Count>3</Count></RestartOnFailure>
    <ExecutionTimeLimit>PT25H</ExecutionTimeLimit><StartWhenAvailable>false</StartWhenAvailable>
    <WakeToRun>false</WakeToRun><AllowHardTerminate>false</AllowHardTerminate>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
  </Settings>
  <Actions Context="Author"><Exec><Command>{command}</Command><Arguments>{arguments}</Arguments>
    <WorkingDirectory>{work}</WorkingDirectory></Exec></Actions>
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


__all__ = ["linux_systemd_unit", "windows_r6_qualification_task_xml", "windows_task_xml"]
