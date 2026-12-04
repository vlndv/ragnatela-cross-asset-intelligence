"""Versioned, secret-free standalone service configuration."""

from __future__ import annotations

from dataclasses import dataclass
from os import environ
from pathlib import Path

from ragnatela.local_data import DATA_ROOT_ENV, resolve_data_root


CONFIG_SCHEMA_VERSION = "RAGNATELA_CONFIG_V1"


@dataclass(frozen=True, slots=True)
class ServiceConfig:
    schema_version: str = CONFIG_SCHEMA_VERSION
    host: str = "127.0.0.1"
    port: int = 8787
    data_root: Path | None = None

    def __post_init__(self) -> None:
        if self.schema_version != CONFIG_SCHEMA_VERSION:
            raise ValueError("unsupported RAGNATELA configuration schema")
        if self.host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("safe default configuration permits loopback hosts only")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("port must be between 1 and 65535")

    @classmethod
    def from_environment(cls) -> "ServiceConfig":
        root = resolve_data_root(environment=environ)
        port_text = environ.get("RAGNATELA_PORT", "8787")
        try:
            port = int(port_text)
        except ValueError as exc:
            raise ValueError("RAGNATELA_PORT must be an integer") from exc
        return cls(
            host=environ.get("RAGNATELA_HOST", "127.0.0.1"),
            port=port,
            data_root=root,
        )


__all__ = ["CONFIG_SCHEMA_VERSION", "DATA_ROOT_ENV", "ServiceConfig"]
