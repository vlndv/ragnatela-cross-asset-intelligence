"""Fail-closed Windows Time evidence for research launch preflight."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

MAX_SYNC_AGE_SECONDS = 3600
MAX_SAMPLE_AGE_SECONDS = 30
_FIELDS = {
    "Leap Indicator",
    "Stratum",
    "Source",
    "Last Successful Sync Time",
    "Last Sync Error",
    "Phase Offset",
}
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$status = @(& "$env:SystemRoot\System32\w32tm.exe" /query /status /verbose)
if ($LASTEXITCODE -ne 0) { throw 'Windows Time status query failed' }
$service = Get-Service -Name W32Time
$sync = $null
$matching = @($status | Where-Object { $_ -match '^Last Successful Sync Time: ' })
if ($matching.Count -eq 1) {
    $stamp = $matching[0].Substring('Last Successful Sync Time: '.Length)
    $parsed = [datetimeoffset]::MinValue
    if ([datetimeoffset]::TryParse($stamp, [cultureinfo]::CurrentCulture,
                                   [Globalization.DateTimeStyles]::AssumeLocal, [ref]$parsed)) {
        $sync = $parsed.ToUniversalTime().ToString('o')
    }
}
@{status=($status -join [Environment]::NewLine); running=($service.Status -eq 'Running');
  sync=$sync; sampled=[datetimeoffset]::UtcNow.ToString('o')} | ConvertTo-Json -Compress
"""


@dataclass(frozen=True, slots=True)
class ClockEvidence:
    synchronized: bool
    absolute_offset_seconds: float
    source: str
    leap_indicator: int | None = None
    stratum: int | None = None
    last_sync_utc: str | None = None
    sampled_utc: str | None = None
    last_sync_error: int | None = None


def parse_windows_status(
    status: str, *, running: bool, last_sync: datetime | None, sampled: datetime, now: datetime
) -> ClockEvidence:
    if not running:
        raise RuntimeError("Windows Time service is not running")
    fields = {}
    for line in status.splitlines():
        label, _, value = line.partition(":")
        if label in _FIELDS:
            if label in fields:
                raise RuntimeError("duplicate Windows Time status field")
            fields[label] = value.strip()
    if set(fields) != _FIELDS or not all(fields.values()):
        raise RuntimeError("incomplete Windows Time status")
    leap = _status_integer(fields["Leap Indicator"])
    stratum = _status_integer(fields["Stratum"])
    error = _status_integer(fields["Last Sync Error"])
    source = fields["Source"]
    if error != 0:
        raise RuntimeError(f"Windows Time reported synchronization error {error}")
    if (
        leap != 0
        or not 1 <= stratum <= 15
        or source.casefold() in {"free-running system clock", "local cmos clock", "unknown", "unspecified"}
    ):
        raise RuntimeError("Windows Time source, leap indicator or stratum is not synchronized")
    offset = re.fullmatch(r"([+-]?[0-9]+(?:\.[0-9]+)?)s", fields["Phase Offset"])
    phase = abs(float(offset[1])) if offset else float("inf")
    if phase > 2.0:
        raise RuntimeError("Windows Time phase offset exceeds the permitted bound")
    if last_sync is None or any(value.utcoffset() is None for value in (last_sync, sampled, now)):
        raise RuntimeError("Windows Time evidence lacks an unambiguous synchronization timestamp")
    if not 0 <= (now - sampled).total_seconds() <= MAX_SAMPLE_AGE_SECONDS:
        raise RuntimeError("Windows Time sample is stale or in the future")
    if not 0 <= (sampled - last_sync).total_seconds() <= MAX_SYNC_AGE_SECONDS:
        raise RuntimeError("Windows Time successful synchronization is stale or in the future")
    return ClockEvidence(
        True, phase, source[:200], leap, stratum, last_sync.isoformat(), sampled.isoformat(), error
    )


def _status_integer(value: str) -> int:
    match = re.match(r"^([0-9]+)(?=\s|\(|$)", value)
    if match is None:
        raise RuntimeError("invalid Windows Time status number")
    return int(match[1])


def windows_clock_probe() -> ClockEvidence:
    if os.name != "nt":
        raise RuntimeError("research launch requires Windows Time")
    powershell = (
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    result = subprocess.run(
        [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    evidence = json.loads(result.stdout)
    return parse_windows_status(
        evidence["status"],
        running=evidence["running"] is True,
        last_sync=datetime.fromisoformat(evidence["sync"]) if evidence["sync"] else None,
        sampled=datetime.fromisoformat(evidence["sampled"]),
        now=datetime.now(UTC),
    )
