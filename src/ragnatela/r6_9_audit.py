"""Private preflight records and one-shot run admission markers."""

from __future__ import annotations

import ctypes
import hmac
import json
import os
import re
import stat
import subprocess
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from ragnatela.canonical import canonical_json_bytes
from ragnatela.r6_9_consent import MAX_ATTEMPTS, PROTOCOL, windows_powershell
from ragnatela.sqlite_authority import require_local_volume

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ragnatela.r6_9_consent import LaunchBinding, VerifiedConsent

SCHEMA = "RAGNATELA_R6_9_PREFLIGHT_AUDIT_V1"
_REASON = re.compile(r"[A-Z][A-Z0-9_]{0,76}")
_HEX = re.compile(r"[0-9a-f]{64}")
_UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?\+00:00")
_ACL = r"""
$ErrorActionPreference = 'Stop'
$data = [Console]::In.ReadToEnd() | ConvertFrom-Json
$current = [Security.Principal.WindowsIdentity]::GetCurrent()
$acl = Get-Acl -LiteralPath $data.path
$allowed = @($current.User.Value, 'S-1-5-18', 'S-1-5-32-544')
$raw = [Security.AccessControl.RawSecurityDescriptor]::new($acl.GetSecurityDescriptorBinaryForm(), 0)
$entries = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
$distinct = @($entries | ForEach-Object { $_.IdentityReference.Value } | Sort-Object -Unique)
if (!$acl.AreAccessRulesProtected -or !$acl.AreAccessRulesCanonical -or $raw.DiscretionaryAcl.Count -ne 3 -or
    $entries.Count -ne 3 -or $distinct.Count -ne 3 -or
    $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $current.User.Value) { exit 3 }
foreach ($entry in $entries) {
    if ($entry.AccessControlType -ne 'Allow' -or $entry.IdentityReference.Value -notin $allowed -or
        $entry.IsInherited -or [int]$entry.FileSystemRights -ne 0x1F01FF -or
        [int]$entry.InheritanceFlags -ne 3 -or [int]$entry.PropagationFlags -ne 0) {
        exit 3
    }
}
"""


class AuditPersistenceError(RuntimeError):
    """Admission is forbidden when durable audit storage cannot be proved."""


class ReplayBlocked(RuntimeError):
    """An immutable attempt or consumption record prevents admission."""


def _private_windows_directory(path: Path) -> None:
    result = subprocess.run(  # nosec B603 - fixed Windows ACL query, data via stdin
        [str(windows_powershell()), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _ACL],
        input=canonical_json_bytes({"path": str(path)}),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode:
        raise AuditPersistenceError("AUDIT_DIRECTORY_ACL_UNVERIFIED")


def _move_without_replace(source: Path, target: Path) -> None:
    if os.name == "nt":
        from ctypes import wintypes

        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        if not move(str(source), str(target), 0x8):  # MOVEFILE_WRITE_THROUGH, no replacement
            code = ctypes.get_last_error()
            if code in {80, 183}:
                raise FileExistsError(code, "audit record already exists")
            raise ctypes.WinError(code)
    else:
        os.link(source, target)
        directory = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def _publish(root: Path, name: str, payload: Mapping[str, Any]) -> None:
    digest = sha256(canonical_json_bytes(dict(payload))).hexdigest()
    content = canonical_json_bytes({"payload": dict(payload), "evidence_sha256": digest})
    descriptor, temporary = tempfile.mkstemp(dir=root, prefix=".unpublished-", suffix=".tmp")
    path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        _move_without_replace(path, root / name)
    finally:
        path.unlink(missing_ok=True)


def checked_record(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as source:
            data = source.read(512_001)
        if len(data) > 512_000:
            raise ValueError("audit record exceeds maximum size")
        value = json.loads(data)
        payload = value["payload"]
        if (
            set(value) != {"payload", "evidence_sha256"}
            or payload["schema"] != SCHEMA
            or value["evidence_sha256"] != sha256(canonical_json_bytes(payload)).hexdigest()
            or canonical_json_bytes(value) != data
        ):
            raise ValueError("audit record not canonical or checksum mismatch")
        return payload
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise AuditPersistenceError("AUDIT_RECORD_INVALID") from exc


def receipt_chain_digest(records: Sequence[Path]) -> str:
    """Seal an ordered review inventory for a separately retained chain digest."""
    if not records or len({record.name for record in records}) != len(records):
        raise AuditPersistenceError("AUDIT_INVENTORY_INVALID")
    previous = "0" * 64
    for record in records:
        payload = checked_record(record)
        previous = sha256(
            canonical_json_bytes({"previous": previous, "filename": record.name, "receipt": payload})
        ).hexdigest()
    return previous


def verify_receipt_chain(records: Sequence[Path], expected_digest: str) -> None:
    if not _HEX.fullmatch(expected_digest) or not hmac.compare_digest(
        receipt_chain_digest(records), expected_digest
    ):
        raise AuditPersistenceError("AUDIT_CHAIN_MISMATCH")


def _safe_trace(trace: Mapping[str, Any]) -> dict[str, Any]:
    allowed_codes = {"code", "classification", "backend", "account_category", "integrity", "mode", "clock"}
    integers = {"pid", "parent_pid", "session", "process_creation_ticks", "parent_creation_ticks", "attempt"}
    hashes = {"image_sha256", "parent_image_sha256", "runtime_tree_sha256", "interpreter_sha256"}
    result = {}
    for key, value in trace.items():
        if (
            key in allowed_codes
            and isinstance(value, str)
            and _REASON.fullmatch(value)
            or key in integers
            and type(value) is int
            and 0 <= value <= (2**64 - 1)
            or key in hashes
            and isinstance(value, str)
            and _HEX.fullmatch(value)
            or key in {"created_utc", "parent_created_utc"}
            and isinstance(value, str)
            and _UTC.fullmatch(value)
        ):
            result[key] = value
    return result


class AuditStore:
    """An existing, private, pinned directory. It never initializes run roots."""

    def __init__(self, binding: LaunchBinding) -> None:
        self.binding = binding
        root = binding.audit_root
        try:
            if any((p / ".git").exists() for p in (root, *root.parents)):
                raise AuditPersistenceError("AUDIT_DIRECTORY_INSIDE_REPOSITORY")
            require_local_volume(root)
            item = root.stat()
            if not stat.S_ISDIR(item.st_mode):
                raise AuditPersistenceError("AUDIT_DIRECTORY_REQUIRED")
            self._identity = binding.audit_file_identity
            self.require_protected()
        except (OSError, subprocess.SubprocessError) as exc:
            raise AuditPersistenceError("AUDIT_DIRECTORY_UNAVAILABLE") from exc
        self._run_key = sha256(binding.run_id.encode("ascii")).hexdigest()

    def _require_identity(self) -> None:
        root = self.binding.audit_root
        status = root.stat()
        if (status.st_dev, status.st_ino) != self._identity or root.resolve() != root:
            raise AuditPersistenceError("AUDIT_DIRECTORY_CHANGED")

    def require_protected(self) -> None:
        try:
            self._require_identity()
            root = self.binding.audit_root
            if os.name == "nt":
                _private_windows_directory(root)
            else:
                item = root.stat()
                if item.st_uid != os.geteuid() or item.st_mode & 0o077:
                    raise AuditPersistenceError("AUDIT_DIRECTORY_ACL_UNVERIFIED")
            self._require_identity()
        except (OSError, subprocess.SubprocessError) as exc:
            raise AuditPersistenceError("AUDIT_DIRECTORY_UNAVAILABLE") from exc

    def _write(self, name: str, payload: Mapping[str, Any]) -> Path:
        try:
            self.require_protected()
            _publish(self.binding.audit_root, name, payload)
            self.require_protected()
            return self.binding.audit_root / name
        except FileExistsError:
            raise
        except OSError as exc:
            raise AuditPersistenceError("AUDIT_PUBLICATION_FAILED") from exc

    def _base(self, kind: str, attempt: str) -> dict[str, Any]:
        binding = self.binding
        return {
            "schema": SCHEMA,
            "record_kind": kind,
            "attempt_id": attempt,
            "observed_utc": datetime.now(UTC).isoformat(),
            "candidate_commit": binding.candidate_commit,
            "candidate_tree": binding.candidate_tree,
            "protocol_identity": PROTOCOL,
            "protocol_fingerprint": binding.fingerprint,
            "run_id": binding.run_id,
            "resource_identities": binding.resources,
        }

    def record(
        self,
        *,
        attempt: str,
        decision: str,
        phase: str,
        reason: str,
        provenance: tuple[Mapping[str, Any], ...] = (),
    ) -> Path:
        if not all(_REASON.fullmatch(value) for value in (decision, phase, reason)):
            raise AuditPersistenceError("AUDIT_UNSAFE_DIAGNOSTIC")
        if not re.fullmatch(r"[0-9a-f]{32}", attempt) or len(provenance) > 512:
            raise AuditPersistenceError("AUDIT_PROVENANCE_BOUNDS")
        payload = self._base("PREFLIGHT_DECISION", attempt) | {
            "decision": decision,
            "last_phase": phase,
            "failed_gate": None if decision == "PREFLIGHT_PASS" else reason,
            "reason_code": reason,
            "process_and_clock_provenance": [_safe_trace(x) for x in provenance],
            "credential_accessed": False,
            "network_transmitted": False,
        }
        return self._write(f"decision-{attempt}-{uuid4().hex}.json", payload)

    def claim_attempt(self, attempt: str, consent: VerifiedConsent) -> int:
        self.require_unused()
        for i in range(1, MAX_ATTEMPTS + 1):
            payload = self._base("ATTEMPT_RESERVED", attempt) | {
                "attempt_number": i,
                "consent_sha256": consent.receipt_sha256,
            }
            try:
                self._write(f"attempt-{self._run_key}-{i}.json", payload)
            except FileExistsError:
                continue
            return i
        raise ReplayBlocked("AUTHORIZATION_ATTEMPTS_EXHAUSTED")

    def require_unused(self) -> None:
        marker = self.binding.audit_root / f"consumed-{self._run_key}.json"
        try:
            marker.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise AuditPersistenceError("AUDIT_CONSUMPTION_STATUS_UNAVAILABLE") from exc
        raise ReplayBlocked("AUTHORIZATION_RUN_ALREADY_CONSUMED")

    def consume(self, attempt: str, consent: VerifiedConsent) -> None:
        payload = self._base("RUN_CONSUMED_BEFORE_CREDENTIAL", attempt) | {
            "consent_sha256": consent.receipt_sha256,
            "credential_accessed": False,
            "network_transmitted": False,
        }
        try:
            self._write(f"consumed-{self._run_key}.json", payload)
        except FileExistsError as exc:
            raise ReplayBlocked("AUTHORIZATION_RUN_ALREADY_CONSUMED") from exc
