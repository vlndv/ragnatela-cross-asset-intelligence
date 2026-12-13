"""Atomic single-host collector ownership and generation fencing."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Self
from uuid import uuid4

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_contracts import iso
from ragnatela.sqlite_authority import connect_database, database_identity, execute_schema

OWNERSHIP_SCHEMA = """
CREATE TABLE IF NOT EXISTS collector_ownership (
    singleton_id INTEGER PRIMARY KEY CHECK(singleton_id = 1),
    owner_id TEXT NOT NULL,
    owner_token TEXT NOT NULL,
    generation INTEGER NOT NULL CHECK(generation > 0),
    process_id INTEGER NOT NULL,
    acquired_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL,
    stale_seconds REAL NOT NULL CHECK(stale_seconds > 0),
    state TEXT NOT NULL,
    released_at TEXT
);
CREATE TABLE IF NOT EXISTS collector_ownership_history (
    event_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    owner_token_hash TEXT NOT NULL,
    generation INTEGER NOT NULL,
    process_id INTEGER NOT NULL,
    occurred_at TEXT NOT NULL,
    event_type TEXT NOT NULL,
    predecessor_generation INTEGER,
    details_json TEXT NOT NULL
);
"""


class ActiveOwnershipError(RuntimeError):
    """A fresh collector already owns the target database."""


class OwnershipLostError(RuntimeError):
    """The caller's token/generation is no longer write-authorized."""


class OwnershipStateError(PermissionError):
    """The authoritative database cannot establish a valid ownership state."""


@dataclass(frozen=True, slots=True)
class OwnershipFence:
    owner_id: str
    owner_token: str
    generation: int
    stale_seconds: float
    database_identity: tuple[int, int]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _token_hash(token: str) -> str:
    from hashlib import sha256

    return sha256(token.encode("utf-8")).hexdigest()


def ensure_ownership_schema(connection: sqlite3.Connection) -> None:
    execute_schema(connection, OWNERSHIP_SCHEMA)


def _authority_time(value: object) -> datetime:
    try:
        result = datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise OwnershipStateError("invalid ownership timestamp") from exc
    if result.utcoffset() is None:
        raise OwnershipStateError("ownership timestamp lacks an offset")
    return result


def read_authority(connection: sqlite3.Connection, *, now: datetime) -> sqlite3.Row | None:
    """Validate externally persisted authority while the caller holds its transaction."""
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ragnatela_backup_manifest'"
    ).fetchone():
        raise OwnershipStateError("backup must be restored before acquiring write authority")
    tables = connection.execute(
        """SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND
        name IN ('collector_ownership','collector_ownership_history')"""
    ).fetchone()[0]
    if tables == 0:
        meta = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
        ).fetchone()
        if meta is not None:
            version = connection.execute(
                "SELECT value FROM schema_meta WHERE key='schema_version'"
            ).fetchone()
            if version is None or version[0] not in {"0", "1", "2", "3"}:
                raise OwnershipStateError("current database is missing authoritative ownership schema")
        return None
    if tables != 2:
        raise OwnershipStateError("incomplete ownership schema")
    rows = connection.execute("SELECT * FROM collector_ownership").fetchall()
    generation = connection.execute("SELECT MAX(generation) FROM collector_ownership_history").fetchone()[0]
    if not rows and generation is None:
        return None
    if len(rows) != 1:
        raise OwnershipStateError("missing or non-singleton authoritative ownership")
    row = rows[0]
    try:
        valid = (
            row["singleton_id"] == 1
            and row["state"] in {"ACTIVE", "RELEASED"}
            and isinstance(row["generation"], int)
            and row["generation"] > 0
            and row["generation"] == generation
            and isinstance(row["process_id"], int)
            and row["process_id"] > 0
            and re.fullmatch(r"[0-9a-f]{32}", str(row["owner_id"])) is not None
            and re.fullmatch(r"[0-9a-f]{32}", str(row["owner_token"])) is not None
            and math.isfinite(float(row["stale_seconds"]))
            and float(row["stale_seconds"]) > 0
        )
        heartbeat = _authority_time(row["heartbeat_at"])
        acquired = _authority_time(row["acquired_at"])
        released = row["released_at"]
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        raise OwnershipStateError("malformed authoritative ownership record") from exc
    if not valid or not acquired <= heartbeat <= now:
        raise OwnershipStateError("invalid authoritative ownership identity or clock")
    if row["state"] == "ACTIVE":
        if released is not None:
            raise OwnershipStateError("active ownership has a release timestamp")
    elif not heartbeat <= _authority_time(released) <= now:
        raise OwnershipStateError("invalid ownership release timestamp")
    return row


def retire_snapshot_authority(connection: sqlite3.Connection, row: sqlite3.Row | None) -> None:
    """Invalidate copied capabilities in unpublished staging while preserving generation history."""
    if row is not None:
        connection.execute(
            """UPDATE collector_ownership SET owner_id=?,owner_token=?,state='RELEASED',
            released_at=heartbeat_at WHERE singleton_id=1""",
            (uuid4().hex, uuid4().hex),
        )


def verify_fence(
    connection: sqlite3.Connection,
    fence: OwnershipFence,
    *,
    now: datetime | None = None,
) -> None:
    moment = (now or _utc_now()).astimezone(UTC)
    try:
        path = Path(connection.execute("PRAGMA database_list").fetchone()[2])
        if database_identity(path) != fence.database_identity:
            raise OwnershipLostError("collector database identity changed")
        row = read_authority(connection, now=moment)
    except (OSError, sqlite3.Error) as exc:
        raise OwnershipLostError("collector ownership could not be established") from exc
    if row is None:
        raise OwnershipLostError("collector ownership row is missing")
    values = (
        dict(row)
        if hasattr(row, "keys")
        else {
            "owner_id": row[1],
            "owner_token": row[2],
            "generation": row[3],
            "heartbeat_at": row[6],
            "stale_seconds": row[7],
            "state": row[8],
        }
    )
    if (
        values["state"] != "ACTIVE"
        or values["owner_id"] != fence.owner_id
        or values["owner_token"] != fence.owner_token
        or int(values["generation"]) != fence.generation
    ):
        raise OwnershipLostError("collector ownership token or generation changed")
    heartbeat = datetime.fromisoformat(str(values["heartbeat_at"]))
    age = (moment - heartbeat).total_seconds()
    stale_seconds = min(float(values["stale_seconds"]), fence.stale_seconds)
    if age < 0:
        raise OwnershipLostError("collector ownership clock moved backwards")
    if age >= stale_seconds:
        raise OwnershipLostError("collector ownership heartbeat expired")


class CollectorOwnership:
    """SQLite-authoritative lease with a non-authoritative JSON evidence mirror."""

    def __init__(
        self,
        database_path: Path,
        lease_path: Path,
        *,
        stale_seconds: float,
        clock: Callable[[], datetime] = _utc_now,
        timeout: float = 30.0,
        before_activation: Callable[[], None] | None = None,
    ) -> None:
        if not math.isfinite(stale_seconds) or stale_seconds <= 0:
            raise ValueError("stale_seconds must be positive")
        self.database_path = Path(database_path).expanduser().resolve()
        self.lease_path = Path(lease_path).expanduser().resolve()
        self.stale_seconds = float(stale_seconds)
        self.clock = clock
        self.timeout = timeout
        self.before_activation = before_activation
        self.owner_id = uuid4().hex
        self.owner_token = uuid4().hex
        self.fence: OwnershipFence | None = None

    def _connect(self, *, create: bool = False) -> sqlite3.Connection:
        return connect_database(self.database_path, create=create, timeout=self.timeout)

    def _mirror_payload(self, moment: datetime) -> dict[str, object]:
        if self.fence is None:
            raise OwnershipLostError("cannot mirror unowned collector lease")
        return {
            "schema": "RAGNATELA_COLLECTOR_OWNERSHIP_V2",
            "owner_id": self.fence.owner_id,
            "token_hash": _token_hash(self.fence.owner_token),
            "generation": self.fence.generation,
            "pid": os.getpid(),
            "heartbeat_at": iso(moment),
            "stale_seconds": self.fence.stale_seconds,
            "authority": "SQLITE_COLLECTOR_OWNERSHIP",
        }

    def _write_mirror(self, moment: datetime) -> None:
        self.lease_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.lease_path.with_name(f".{self.lease_path.name}.{self.owner_id}.tmp")
        data = canonical_json_bytes(self._mirror_payload(moment))
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, data)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        for attempt in range(4):
            try:
                temporary.replace(self.lease_path)
                break
            except PermissionError:
                if attempt == 3:
                    temporary.unlink(missing_ok=True)
                    raise
                time.sleep(0.02 * (attempt + 1))

    def _archive_predecessor_mirror(self, generation: int, moment: datetime) -> None:
        if not self.lease_path.exists():
            return
        archive = self.lease_path.with_name(
            f"{self.lease_path.name}.stale.g{generation}.{int(moment.timestamp())}"
        )
        try:
            archive.write_bytes(self.lease_path.read_bytes())
        except OSError:
            # The database transition remains authoritative; mirror archival is evidence only.
            return

    def acquire(self) -> OwnershipFence:
        connection = self._connect(create=True)
        try:
            connection.execute("BEGIN IMMEDIATE")
            moment = self.clock().astimezone(UTC)
            row = read_authority(connection, now=moment)
            predecessor: int | None = None
            event_type = "ACQUIRED"
            if row is not None:
                predecessor = int(row["generation"])
                heartbeat = datetime.fromisoformat(str(row["heartbeat_at"]))
                age = (moment - heartbeat).total_seconds()
                if row["state"] == "ACTIVE" and 0 <= age < float(row["stale_seconds"]):
                    raise ActiveOwnershipError(
                        f"collector generation {predecessor} is active for pid {row['process_id']}"
                    )
                event_type = "STALE_TAKEOVER" if row["state"] == "ACTIVE" else "ACQUIRED"
                generation = predecessor + 1
            else:
                if self.lease_path.exists():
                    raise OwnershipStateError("lease mirror exists without authoritative ownership")
                ensure_ownership_schema(connection)
                generation = 1
            self.fence = OwnershipFence(
                self.owner_id,
                self.owner_token,
                generation,
                self.stale_seconds,
                database_identity(self.database_path),
            )
            connection.execute(
                """INSERT INTO collector_ownership(
                singleton_id,owner_id,owner_token,generation,process_id,acquired_at,
                heartbeat_at,stale_seconds,state,released_at) VALUES(1,?,?,?,?,?,?,?,'ACTIVE',NULL)
                ON CONFLICT(singleton_id) DO UPDATE SET
                owner_id=excluded.owner_id,owner_token=excluded.owner_token,
                generation=excluded.generation,process_id=excluded.process_id,
                acquired_at=excluded.acquired_at,heartbeat_at=excluded.heartbeat_at,
                stale_seconds=excluded.stale_seconds,state='ACTIVE',released_at=NULL""",
                (
                    self.owner_id,
                    self.owner_token,
                    generation,
                    os.getpid(),
                    iso(moment),
                    iso(moment),
                    self.stale_seconds,
                ),
            )
            connection.execute(
                "INSERT INTO collector_ownership_history VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    uuid4().hex,
                    self.owner_id,
                    _token_hash(self.owner_token),
                    generation,
                    os.getpid(),
                    iso(moment),
                    event_type,
                    predecessor,
                    json.dumps({"stale_seconds": self.stale_seconds}, sort_keys=True),
                ),
            )
            if event_type == "STALE_TAKEOVER" and predecessor is not None:
                self._archive_predecessor_mirror(predecessor, moment)
            if self.before_activation is not None:
                self.before_activation()
            self._write_mirror(moment)
            connection.commit()
            return self.fence
        except Exception:
            connection.rollback()
            self.fence = None
            raise
        finally:
            connection.close()

    def heartbeat(self) -> None:
        if self.fence is None:
            raise OwnershipLostError("collector ownership is not acquired")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            moment = self.clock().astimezone(UTC)
            verify_fence(connection, self.fence, now=moment)
            connection.execute(
                """UPDATE collector_ownership SET heartbeat_at=?
                WHERE singleton_id=1 AND owner_id=? AND owner_token=? AND generation=? AND state='ACTIVE'""",
                (iso(moment), self.owner_id, self.owner_token, self.fence.generation),
            )
            if connection.total_changes != 1:
                raise OwnershipLostError("collector ownership renewal was rejected")
            self._write_mirror(moment)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def release(self) -> bool:
        if self.fence is None:
            return False
        fence = self.fence
        connection = self._connect()
        released = False
        try:
            connection.execute("BEGIN IMMEDIATE")
            moment = self.clock().astimezone(UTC)
            try:
                if database_identity(self.database_path) != fence.database_identity:
                    connection.rollback()
                    return False
                row = read_authority(connection, now=moment)
            except OSError:
                connection.rollback()
                return False
            if row is None or (
                row["state"] != "ACTIVE"
                or row["owner_id"] != fence.owner_id
                or row["owner_token"] != fence.owner_token
                or int(row["generation"]) != fence.generation
            ):
                connection.rollback()
                return False
            connection.execute(
                """UPDATE collector_ownership SET state='RELEASED',released_at=?
                WHERE singleton_id=1 AND owner_id=? AND owner_token=? AND generation=?""",
                (iso(moment), fence.owner_id, fence.owner_token, fence.generation),
            )
            connection.execute(
                "INSERT INTO collector_ownership_history VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    uuid4().hex,
                    fence.owner_id,
                    _token_hash(fence.owner_token),
                    fence.generation,
                    os.getpid(),
                    iso(moment),
                    "RELEASED",
                    None,
                    "{}",
                ),
            )
            if self.lease_path.exists():
                try:
                    mirror = json.loads(self.lease_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, json.JSONDecodeError):
                    mirror = {}
                if mirror.get("owner_id") == fence.owner_id and mirror.get("generation") == fence.generation:
                    self.lease_path.unlink(missing_ok=True)
            connection.commit()
            released = True
            return True
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
            if released:
                self.fence = None

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


class OwnershipSupervisor:
    """One bounded heartbeat worker whose first failure permanently revokes work."""

    def __init__(self, ownership: CollectorOwnership, *, interval_seconds: float) -> None:
        if interval_seconds <= 0 or interval_seconds >= ownership.stale_seconds:
            raise ValueError("heartbeat interval must be positive and below stale threshold")
        self.ownership = ownership
        self.interval_seconds = interval_seconds
        self._stop = threading.Event()
        self._failed = threading.Event()
        self._error: BaseException | None = None
        self._renew_lock = threading.Lock()
        self._last_renewed_at = ownership.clock().astimezone(UTC)
        self._thread = threading.Thread(
            target=self._run,
            name=f"ragnatela-ownership-g{ownership.fence.generation if ownership.fence else 'pending'}",
            daemon=True,
        )

    @property
    def error(self) -> BaseException | None:
        return self._error

    def assert_healthy(self) -> None:
        if self._failed.is_set():
            raise OwnershipLostError("ownership heartbeat supervisor failed") from self._error

    def _renew(self) -> None:
        with self._renew_lock:
            self.ownership.heartbeat()
            self._last_renewed_at = self.ownership.clock().astimezone(UTC)

    def renew_if_due(self) -> None:
        """Support deterministic clocks while the worker protects blocking calls."""
        self.assert_healthy()
        moment = self.ownership.clock().astimezone(UTC)
        elapsed = (moment - self._last_renewed_at).total_seconds()
        if elapsed < 0:
            raise OwnershipLostError("ownership supervision clock moved backwards")
        if elapsed >= self.interval_seconds:
            try:
                self._renew()
            except BaseException as exc:
                self._error = exc
                self._failed.set()
                raise OwnershipLostError("ownership renewal failed") from exc

    def _run(self) -> None:
        deadline = time.monotonic() + self.interval_seconds
        while not self._stop.is_set():
            if self._stop.wait(max(0.0, deadline - time.monotonic())):
                return
            try:
                self._renew()
            except BaseException as exc:  # noqa: BLE001 - security boundary latches all failures
                self._error = exc
                self._failed.set()
                return
            deadline += self.interval_seconds
            if deadline <= time.monotonic():
                deadline = time.monotonic() + self.interval_seconds

    def start(self) -> None:
        if self.ownership.fence is None:
            raise RuntimeError("ownership must be acquired before supervision")
        self._thread.start()

    def stop(self, *, timeout: float = 10.0) -> None:
        self._stop.set()
        if self._thread.ident is not None:
            self._thread.join(timeout)
            if self._thread.is_alive():
                raise TimeoutError("ownership heartbeat supervisor did not stop")

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()


__all__ = [
    "ActiveOwnershipError",
    "CollectorOwnership",
    "OwnershipFence",
    "OwnershipLostError",
    "OwnershipSupervisor",
    "ensure_ownership_schema",
    "verify_fence",
]
