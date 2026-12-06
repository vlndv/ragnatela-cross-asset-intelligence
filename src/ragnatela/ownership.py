"""Atomic single-host collector ownership and generation fencing."""

from __future__ import annotations

import json
import os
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


@dataclass(frozen=True, slots=True)
class OwnershipFence:
    owner_id: str
    owner_token: str
    generation: int
    stale_seconds: float


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _token_hash(token: str) -> str:
    from hashlib import sha256

    return sha256(token.encode("utf-8")).hexdigest()


def ensure_ownership_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(OWNERSHIP_SCHEMA)


def verify_fence(
    connection: sqlite3.Connection,
    fence: OwnershipFence,
    *,
    now: datetime | None = None,
) -> None:
    row = connection.execute("SELECT * FROM collector_ownership WHERE singleton_id=1").fetchone()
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
    moment = (now or _utc_now()).astimezone(UTC)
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
    ) -> None:
        if stale_seconds <= 0:
            raise ValueError("stale_seconds must be positive")
        self.database_path = Path(database_path).expanduser().resolve()
        self.lease_path = Path(lease_path).expanduser().resolve()
        self.stale_seconds = float(stale_seconds)
        self.clock = clock
        self.timeout = timeout
        self.owner_id = uuid4().hex
        self.owner_token = uuid4().hex
        self.fence: OwnershipFence | None = None

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=self.timeout)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {max(1, int(self.timeout * 1000))}")
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute("PRAGMA synchronous = FULL")
                ensure_ownership_schema(connection)
                connection.commit()
                return connection
            except sqlite3.OperationalError as exc:
                connection.rollback()
                if "locked" not in str(exc).lower() or time.monotonic() >= deadline:
                    connection.close()
                    raise
                time.sleep(0.02)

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
        moment = self.clock().astimezone(UTC)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM collector_ownership WHERE singleton_id=1").fetchone()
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
                if age < 0 and row["state"] == "ACTIVE":
                    raise ActiveOwnershipError("active collector heartbeat is in the future")
                event_type = "STALE_TAKEOVER" if row["state"] == "ACTIVE" else "ACQUIRED"
                generation = predecessor + 1
            else:
                generation = 1
            self.fence = OwnershipFence(self.owner_id, self.owner_token, generation, self.stale_seconds)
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
        moment = self.clock().astimezone(UTC)
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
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
        moment = self.clock().astimezone(UTC)
        connection = self._connect()
        released = False
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM collector_ownership WHERE singleton_id=1").fetchone()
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
