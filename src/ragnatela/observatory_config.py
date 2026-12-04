"""Portable configuration for the unattended observatory."""

from __future__ import annotations

from dataclasses import dataclass
from os import environ
from pathlib import Path
import platform


OBSERVATORY_CONFIG_VERSION = "RAGNATELA_OBSERVATORY_CONFIG_V1"


def default_state_root(environment: dict[str, str] | None = None) -> Path:
    values = environ if environment is None else environment
    explicit = values.get("RAGNATELA_STATE_ROOT")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if platform.system() == "Windows" and values.get("LOCALAPPDATA"):
        return (Path(values["LOCALAPPDATA"]) / "RAGNATELA").resolve()
    state_home = values.get("XDG_STATE_HOME")
    if state_home:
        return (Path(state_home) / "ragnatela").expanduser().resolve()
    return (Path.home() / ".local" / "state" / "ragnatela").resolve()


@dataclass(frozen=True, slots=True)
class ObservatoryConfig:
    state_root: Path
    poll_seconds: float = 60.0
    heartbeat_seconds: float = 15.0
    lease_stale_seconds: float = 120.0
    reconnect_attempts: int = 3
    reconnect_base_seconds: float = 1.0
    circuit_failure_threshold: int = 5
    circuit_reset_seconds: float = 300.0
    queue_limit: int = 10_000
    config_version: str = OBSERVATORY_CONFIG_VERSION

    def __post_init__(self) -> None:
        if self.config_version != OBSERVATORY_CONFIG_VERSION:
            raise ValueError("unsupported observatory configuration")
        root = Path(self.state_root).expanduser().resolve()
        object.__setattr__(self, "state_root", root)
        for name in ("poll_seconds", "heartbeat_seconds", "lease_stale_seconds", "reconnect_base_seconds", "circuit_reset_seconds"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.reconnect_attempts < 0 or self.circuit_failure_threshold < 1 or self.queue_limit < 1:
            raise ValueError("retry, circuit and queue limits are invalid")
        if self.heartbeat_seconds >= self.lease_stale_seconds:
            raise ValueError("heartbeat interval must be shorter than lease expiry")

    @property
    def database_path(self) -> Path:
        return self.state_root / "ragnatela.sqlite3"

    @property
    def parquet_root(self) -> Path:
        return self.state_root / "parquet"

    @property
    def log_root(self) -> Path:
        return self.state_root / "logs"

    @property
    def lease_path(self) -> Path:
        return self.state_root / "collector.lease.json"

    @property
    def stop_path(self) -> Path:
        return self.state_root / "collector.stop"

    @classmethod
    def from_environment(cls, environment: dict[str, str] | None = None) -> "ObservatoryConfig":
        values = environ if environment is None else environment
        return cls(
            state_root=default_state_root(values),
            poll_seconds=float(values.get("RAGNATELA_POLL_SECONDS", "60")),
            heartbeat_seconds=float(values.get("RAGNATELA_HEARTBEAT_SECONDS", "15")),
            lease_stale_seconds=float(values.get("RAGNATELA_LEASE_STALE_SECONDS", "120")),
            reconnect_attempts=int(values.get("RAGNATELA_RECONNECT_ATTEMPTS", "3")),
            reconnect_base_seconds=float(values.get("RAGNATELA_RECONNECT_BASE_SECONDS", "1")),
            circuit_failure_threshold=int(values.get("RAGNATELA_CIRCUIT_FAILURE_THRESHOLD", "5")),
            circuit_reset_seconds=float(values.get("RAGNATELA_CIRCUIT_RESET_SECONDS", "300")),
            queue_limit=int(values.get("RAGNATELA_QUEUE_LIMIT", "10000")),
        )

    def ensure_directories(self) -> None:
        self.state_root.mkdir(parents=True, exist_ok=True)
        self.parquet_root.mkdir(parents=True, exist_ok=True)
        self.log_root.mkdir(parents=True, exist_ok=True)


__all__ = ["OBSERVATORY_CONFIG_VERSION", "ObservatoryConfig", "default_state_root"]
