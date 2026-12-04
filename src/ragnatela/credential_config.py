"""Explicit RAGNATELA-only credential sources.

No implicit disk, shell-history, process-memory, or cross-project discovery is
performed.  Secret values are held only for provider construction.
"""

from __future__ import annotations

import ctypes
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum

DEFAULT_WINDOWS_TARGET = "RAGNATELA/OANDA/PRACTICE"


class CredentialConfigurationError(RuntimeError):
    pass


class CredentialSource(str, Enum):
    PROCESS_ENVIRONMENT = "PROCESS_ENVIRONMENT"
    WINDOWS_CREDENTIAL_MANAGER = "WINDOWS_CREDENTIAL_MANAGER"


@dataclass(frozen=True, slots=True)
class SecretMaterial:
    source_type: CredentialSource
    value: str = field(repr=False)


def _read_windows_generic_credential(target: str) -> str | None:
    if os.name != "nt":
        raise CredentialConfigurationError("Windows Credential Manager is unavailable on this platform")

    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    credential_pointer = ctypes.POINTER(Credential)()
    advapi = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    advapi.CredReadW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.POINTER(Credential)),
    ]
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = [ctypes.c_void_p]
    if not advapi.CredReadW(target, 1, 0, ctypes.byref(credential_pointer)):
        error = ctypes.get_last_error()
        if error == 1168:
            return None
        raise CredentialConfigurationError("RAGNATELA Windows credential lookup failed")
    try:
        credential = credential_pointer.contents
        raw = ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize)
        try:
            value = raw.decode("utf-16-le").rstrip("\x00")
        except UnicodeDecodeError:
            value = raw.decode("utf-8")
        return value
    finally:
        advapi.CredFree(credential_pointer)


def load_oanda_credential(
    environment: Mapping[str, str] | None = None,
    *,
    windows_reader: Callable[[str], str | None] = _read_windows_generic_credential,
) -> SecretMaterial | None:
    values = os.environ if environment is None else environment
    selector = values.get(
        "RAGNATELA_OANDA_CREDENTIAL_SOURCE",
        CredentialSource.PROCESS_ENVIRONMENT.value,
    ).strip().upper()
    try:
        source = CredentialSource(selector)
    except ValueError as exc:
        raise CredentialConfigurationError("unsupported RAGNATELA OANDA credential source") from exc
    if source is CredentialSource.PROCESS_ENVIRONMENT:
        value = values.get("RAGNATELA_OANDA_API_TOKEN", "")
    else:
        target = values.get("RAGNATELA_OANDA_CREDENTIAL_TARGET", DEFAULT_WINDOWS_TARGET).strip()
        if not target or not target.startswith("RAGNATELA/"):
            raise CredentialConfigurationError("Windows credential target must be RAGNATELA-specific")
        value = windows_reader(target) or ""
    if not value:
        return None
    if value != value.strip() or any(character in value for character in ("\r", "\n", "\x00")):
        raise CredentialConfigurationError("configured OANDA credential is malformed")
    return SecretMaterial(source_type=source, value=value)


__all__ = [
    "DEFAULT_WINDOWS_TARGET",
    "CredentialConfigurationError",
    "CredentialSource",
    "SecretMaterial",
    "load_oanda_credential",
]
