"""SQLite connection and staged publication primitives for authoritative state."""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


def execute_schema(connection: sqlite3.Connection, script: str) -> None:
    """Execute static DDL without sqlite3.executescript's implicit commit."""
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("incomplete static SQLite schema statement")


@contextmanager
def staged_database(target: Path) -> Iterator[Path]:
    """Give an operation private staging on the target filesystem."""
    require_local_volume(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".ragnatela-sqlite-", dir=target.parent) as staging:
        yield Path(staging) / "state.sqlite3"


def publish_new(staged: Path, target: Path) -> None:
    """Atomically publish a closed SQLite file without replacing any prior identity."""
    occupied_sidecar = any(
        target.with_name(target.name + suffix).exists() for suffix in ("-wal", "-shm", "-journal")
    )
    if occupied_sidecar and not target.exists():
        raise PermissionError("SQLite publication target has orphaned sidecars")
    if os.name == "nt":
        # Windows rename refuses an existing destination.
        staged.rename(target)
    else:
        os.link(staged, target)
        staged.unlink()


def connect_database(
    path: Path, *, timeout: float, read_only: bool = False, create: bool = False
) -> sqlite3.Connection:
    if not read_only:
        require_local_volume(path)
    if create and not path.exists():
        with staged_database(path) as staged:
            with closing(sqlite3.connect(staged, timeout=timeout)) as connection:
                connection.execute("PRAGMA journal_mode = WAL")
            try:
                publish_new(staged, path)
            except FileExistsError:
                # A concurrent initializer won. Use the resulting stable database.
                pass
    if not read_only:
        database_identity(path)
    mode = "ro" if read_only else "rw"
    connection = sqlite3.connect(
        f"{path.as_uri()}?mode={mode}", uri=True, timeout=timeout, isolation_level=None
    )
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        if not read_only:
            connection.execute("PRAGMA synchronous = FULL")
        return connection
    except BaseException:
        connection.close()
        raise


def database_identity(path: Path) -> tuple[int, int]:
    identity = path.stat()
    if identity.st_nlink != 1 or identity.st_ino == 0:
        raise PermissionError("SQLite writer requires a stable, single-link database identity")
    return identity.st_dev, identity.st_ino


def require_local_volume(path: Path) -> None:
    """Reject remote and removable Windows resources for live write authority."""
    if os.name == "nt":
        from ctypes import WinDLL, wintypes

        drive_type = WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        drive_type.argtypes = [wintypes.LPCWSTR]
        drive_type.restype = wintypes.UINT
        if drive_type(path.anchor) != 3:  # DRIVE_FIXED
            raise PermissionError("write authority requires a local fixed Windows volume")
