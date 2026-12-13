"""Versioned, signed consent for a future R6.9 admission only."""

from __future__ import annotations

import base64
import math
import os
import re
import stat
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.r6_5_1_runner import R655V7Protocol, authorization_draft
from ragnatela.r6_5_live_ab import root_identity

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

PROTOCOL = "RAGNATELA_R6_9_LAUNCH_ATTESTATION_PROTOCOL_V1"
SCHEMA = "RAGNATELA_R6_9_OWNER_CONSENT_V1"
MAX_AGE_SECONDS = 900
FUTURE_SKEW_SECONDS = 2
MAX_ATTEMPTS = 3
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)")
_RUN = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,63}")
_POLICY = {
    "launcher": "WINDOWS_OS_OBSERVED_GENERATION_AND_V5_CONFLICT_GATE",
    "consent": "RSA_PSS_SHA256_PINNED_OWNER_PUBLIC_KEY",
    "approval_max_age_seconds": MAX_AGE_SECONDS,
    "approval_future_skew_seconds": FUTURE_SKEW_SECONDS,
    "attempt_limit": MAX_ATTEMPTS,
    "first_credential_admission": "FRESH_CLOCK_AND_EXCLUSIVE_CONSUMED_RUN_RECORD",
    "audit": "PRIVATE_NO_REPLACE_CHECKSUMMED_RECORDS_V1",
}
_VERIFY = r"""
$ErrorActionPreference = 'Stop'
$j = [Console]::In.ReadToEnd() | ConvertFrom-Json
$key = New-Object System.Security.Cryptography.RSAParameters
$key.Modulus = [Convert]::FromBase64String($j.modulus)
$key.Exponent = [Convert]::FromBase64String($j.exponent)
$rsa = New-Object System.Security.Cryptography.RSACng
try {
    $rsa.ImportParameters($key)
    $ok = $rsa.VerifyData([Convert]::FromBase64String($j.message),
        [Convert]::FromBase64String($j.signature),
        [System.Security.Cryptography.HashAlgorithmName]::SHA256,
        [System.Security.Cryptography.RSASignaturePadding]::Pss)
    if (-not $ok) { exit 3 }
} finally { $rsa.Dispose() }
"""


class ConsentError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class LaunchBinding:
    candidate_commit: str
    candidate_tree: str
    run_id: str
    state_root: Path
    evidence_root: Path
    audit_root: Path
    audit_file_identity: tuple[int, int] = field(init=False)

    def __post_init__(self) -> None:
        R655V7Protocol(self.candidate_commit, self.candidate_tree)
        if not _RUN.fullmatch(self.run_id):
            raise ValueError("invalid R6.9 run ID")
        roots = (self.state_root, self.evidence_root, self.audit_root)
        if not all(path.is_absolute() for path in roots):
            raise ValueError("R6.9 roots must be absolute")
        for component in (self.audit_root, *self.audit_root.parents):
            metadata = component.lstat()
            if stat.S_ISLNK(metadata.st_mode) or (
                getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ValueError("audit directory path contains a reparse point or symbolic link")
        canonical = tuple(path.resolve() for path in roots)
        for i, path in enumerate(canonical):
            if any(path.is_relative_to(other) or other.is_relative_to(path) for other in canonical[:i]):
                raise ValueError("R6.9 roots must not overlap")
        for field_name, path in zip(("state_root", "evidence_root", "audit_root"), canonical, strict=True):
            object.__setattr__(self, field_name, path)
        info = self.audit_root.stat()
        if info.st_ino == 0:
            raise ValueError("audit volume did not expose a stable file identity")
        object.__setattr__(self, "audit_file_identity", (info.st_dev, info.st_ino))

    @property
    def resources(self) -> dict[str, str]:
        return {
            "state": root_identity(self.state_root),
            "evidence": root_identity(self.evidence_root),
            "audit": sha256(
                canonical_json_bytes(
                    {
                        "path_identity": root_identity(self.audit_root),
                        "file_identity": self.audit_file_identity,
                    }
                )
            ).hexdigest(),
            "listener": "NONE_V7_COMPARISON",
        }

    @property
    def fingerprint(self) -> str:
        frozen = R655V7Protocol(self.candidate_commit, self.candidate_tree)
        return sha256(
            canonical_json_bytes({"identity": PROTOCOL, "policy": _POLICY, "v7": frozen.payload()})
        ).hexdigest()

    def pending(self) -> dict[str, Any]:
        v7 = R655V7Protocol(self.candidate_commit, self.candidate_tree)
        fields = authorization_draft(
            protocol=v7, run_id=self.run_id, state_root=self.state_root, evidence_root=self.evidence_root
        )
        return fields | {
            "schema": SCHEMA,
            "protocol_identity": PROTOCOL,
            "protocol_fingerprint": self.fingerprint,
            "scoped_resources": self.resources,
            "approval_policy": dict(_POLICY),
            "approval_signature": None,
            "owner_key_sha256": None,
        }


@dataclass(frozen=True, slots=True)
class VerifiedConsent:
    receipt_sha256: str
    approved: datetime

    def require_current(self, now: datetime) -> None:
        if now.utcoffset() is None:
            raise ConsentError("AUTHORIZATION_CLOCK_INVALID")
        age = (now.astimezone(UTC) - self.approved).total_seconds()
        if not math.isfinite(age) or age < -FUTURE_SKEW_SECONDS:
            raise ConsentError("AUTHORIZATION_FUTURE")
        if age >= MAX_AGE_SECONDS:
            raise ConsentError("AUTHORIZATION_EXPIRED")


def verify_consent(
    binding: LaunchBinding,
    receipt: Mapping[str, Any],
    *,
    now: datetime,
    pinned_owner_key: str | None,
    public_key: Mapping[str, str],
    verify_signature: Callable[[bytes, str, Mapping[str, str]], bool],
) -> VerifiedConsent:
    expected = binding.pending()
    expected["decision"] = "AUTHORIZED"
    fields = {"approved_timestamp", "approval_signature", "owner_key_sha256"}
    bound = expected.keys() - fields
    if receipt.keys() != expected.keys() or canonical_json_bytes(
        {key: receipt[key] for key in bound}
    ) != canonical_json_bytes({key: expected[key] for key in bound}):
        raise ConsentError("AUTHORIZATION_INVALID")
    timestamp = receipt["approved_timestamp"]
    if not isinstance(timestamp, str) or not _UTC_TIMESTAMP.fullmatch(timestamp):
        raise ConsentError("AUTHORIZATION_TIMESTAMP_INVALID")
    try:
        approved = datetime.fromisoformat(timestamp)
    except ValueError as exc:
        raise ConsentError("AUTHORIZATION_TIMESTAMP_INVALID") from exc
    consent = VerifiedConsent(sha256(canonical_json_bytes(dict(receipt))).hexdigest(), approved)
    consent.require_current(now)
    if not pinned_owner_key or set(public_key) != {"modulus", "exponent"}:
        raise ConsentError("OWNER_TRUST_ANCHOR_UNAVAILABLE")
    actual_key = sha256(canonical_json_bytes(dict(public_key))).hexdigest()
    if actual_key != pinned_owner_key or receipt["owner_key_sha256"] != pinned_owner_key:
        raise ConsentError("AUTHORIZATION_OWNER_KEY_MISMATCH")
    signature = receipt["approval_signature"]
    signed = {k: v for k, v in receipt.items() if k != "approval_signature"}
    if not isinstance(signature, str) or not verify_signature(
        canonical_json_bytes(signed), signature, public_key
    ):
        raise ConsentError("AUTHORIZATION_SIGNATURE_INVALID")
    return consent


def windows_powershell() -> Path:
    root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    if os.name != "nt" or not root.is_absolute():
        raise OSError("Windows PowerShell is unavailable")
    return root / "System32/WindowsPowerShell/v1.0/powershell.exe"


def owner_key_fingerprint(key: Mapping[str, str]) -> str:
    """Fingerprint canonical public RSA parameters for independent owner confirmation."""
    if set(key) != {"modulus", "exponent"}:
        raise ConsentError("OWNER_PUBLIC_KEY_INVALID")
    try:
        modulus = base64.b64decode(key["modulus"], validate=True)
    except (TypeError, ValueError):
        raise ConsentError("OWNER_PUBLIC_KEY_INVALID") from None
    if (
        len(modulus) not in (256, 384, 512)
        or not modulus[0] & 0x80
        or not modulus[-1] & 1
        or base64.b64encode(modulus).decode("ascii") != key["modulus"]
        or key["exponent"] != "AQAB"
    ):
        raise ConsentError("OWNER_PUBLIC_KEY_INVALID")
    return sha256(canonical_json_bytes(dict(key))).hexdigest()


def verify_windows_owner_signature(message: bytes, signature: str, key: Mapping[str, str]) -> bool:
    try:
        owner_key_fingerprint(key)
        signed = base64.b64decode(signature, validate=True)
    except (TypeError, ValueError):
        return False
    if (
        len(signed) != len(base64.b64decode(key["modulus"]))
        or base64.b64encode(signed).decode("ascii") != signature
    ):
        return False
    data = dict(key) | {"message": base64.b64encode(message).decode("ascii"), "signature": signature}
    try:
        result = subprocess.run(  # nosec B603 - fixed Windows operation, JSON on stdin
            [str(windows_powershell()), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _VERIFY],
            input=canonical_json_bytes(data),
            capture_output=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0
