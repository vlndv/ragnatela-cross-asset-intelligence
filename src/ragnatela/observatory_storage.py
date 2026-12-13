"""SQLite operational store with append-only analytical history.

The collector is the sole writer. Dashboards use :meth:`open_read_only` and
never own the collector lifecycle.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager, nullcontext
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_contracts import (
    DataQuality,
    GraphEdge,
    GraphNode,
    ObservationRecord,
    RelationshipRecord,
    iso,
)
from ragnatela.ownership import (
    OwnershipFence,
    ensure_ownership_schema,
    read_authority,
    retire_snapshot_authority,
    verify_fence,
)
from ragnatela.sqlite_authority import connect_database, execute_schema, publish_new, staged_database

SCHEMA_VERSION = 4

COLLECTOR_FENCED_WRITER = "COLLECTOR_FENCED_WRITER"
CONTROLLED_OFFLINE_RESEARCH_WRITER = "CONTROLLED_OFFLINE_RESEARCH_WRITER"
MAINTENANCE_WRITER = "INITIALIZATION_OR_MIGRATION"
READ_ONLY_READER = "READ_ONLY_READER"
_BACKUP_SCHEMA = "RAGNATELA_SQLITE_BACKUP_V1"


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collection_runs (
    run_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    inserted_count INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS observations (
    record_id TEXT PRIMARY KEY,
    instrument TEXT NOT NULL,
    source TEXT NOT NULL,
    source_symbol TEXT NOT NULL,
    source_timestamp TEXT NOT NULL,
    receipt_timestamp TEXT NOT NULL,
    first_available_timestamp TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    price_basis TEXT NOT NULL,
    value_text TEXT,
    unit TEXT NOT NULL,
    currency TEXT,
    bid_text TEXT,
    ask_text TEXT,
    open_text TEXT,
    high_text TEXT,
    low_text TEXT,
    close_text TEXT,
    volume_text TEXT,
    market_status TEXT NOT NULL,
    freshness_seconds INTEGER,
    quality TEXT NOT NULL,
    quality_flags_json TEXT NOT NULL,
    collection_run_id TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_observation_lookup
    ON observations(instrument, source_timestamp, first_available_timestamp);
CREATE TABLE IF NOT EXISTS provider_cursors (
    provider TEXT NOT NULL,
    stream TEXT NOT NULL,
    cursor TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(provider, stream)
);
CREATE TABLE IF NOT EXISTS data_gaps (
    gap_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    instrument TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    details_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS relationships (
    record_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    left_instrument TEXT NOT NULL,
    right_instrument TEXT,
    as_of TEXT NOT NULL,
    available_at TEXT NOT NULL,
    window TEXT NOT NULL,
    sample_count INTEGER NOT NULL,
    algorithm_version TEXT NOT NULL,
    value_text TEXT,
    classification TEXT NOT NULL,
    quality TEXT NOT NULL,
    source_observation_ids_json TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_relationship_history
    ON relationships(kind, left_instrument, right_instrument, as_of, available_at);
CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    node_type TEXT NOT NULL,
    natural_key TEXT NOT NULL,
    label TEXT NOT NULL,
    attributes_json TEXT NOT NULL,
    PRIMARY KEY(node_id, valid_from, recorded_at)
);
CREATE TABLE IF NOT EXISTS graph_edges (
    edge_id TEXT PRIMARY KEY,
    edge_type TEXT NOT NULL,
    from_node_id TEXT NOT NULL,
    to_node_id TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    relationship_record_id TEXT,
    attributes_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_graph_edge_time
    ON graph_edges(recorded_at, valid_from, edge_type);
CREATE TABLE IF NOT EXISTS prospective_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    available_at TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    input_snapshot_json TEXT NOT NULL,
    eligibility_version TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prospective_outcomes (
    event_id TEXT NOT NULL,
    horizon_seconds INTEGER NOT NULL,
    matures_at TEXT NOT NULL,
    status TEXT NOT NULL,
    evaluated_at TEXT,
    value_text TEXT,
    quality TEXT,
    details_json TEXT NOT NULL,
    PRIMARY KEY(event_id, horizon_seconds),
    FOREIGN KEY(event_id) REFERENCES prospective_events(event_id)
);
CREATE TABLE IF NOT EXISTS service_heartbeats (
    service_id TEXT PRIMARY KEY,
    process_id INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL,
    state TEXT NOT NULL,
    metrics_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_documents (
    document_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_requests (
    request_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    endpoint_class TEXT NOT NULL,
    http_method TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    outcome TEXT NOT NULL,
    status_code INTEGER,
    record_count INTEGER NOT NULL,
    bytes_received INTEGER NOT NULL,
    retry_count INTEGER NOT NULL,
    rate_limit_state TEXT NOT NULL,
    estimated_expenditure_usd TEXT NOT NULL,
    data_quality TEXT NOT NULL,
    details_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_provider_requests
    ON provider_requests(provider, started_at, endpoint_class);
CREATE TABLE IF NOT EXISTS observation_revisions (
    record_id TEXT PRIMARY KEY,
    logical_observation_id TEXT NOT NULL,
    revision_number INTEGER NOT NULL,
    supersedes_record_id TEXT,
    correction_recorded_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    FOREIGN KEY(record_id) REFERENCES observations(record_id),
    FOREIGN KEY(supersedes_record_id) REFERENCES observations(record_id),
    UNIQUE(logical_observation_id, revision_number)
);
CREATE INDEX IF NOT EXISTS ix_observation_revision_identity
    ON observation_revisions(logical_observation_id, revision_number, correction_recorded_at);
CREATE TABLE IF NOT EXISTS event_state_history (
    event_id TEXT NOT NULL,
    state TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    details_json TEXT NOT NULL,
    PRIMARY KEY(event_id, state, recorded_at),
    FOREIGN KEY(event_id) REFERENCES prospective_events(event_id)
);
CREATE TABLE IF NOT EXISTS operational_alerts (
    alert_id TEXT PRIMARY KEY,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    status TEXT NOT NULL,
    evidence_json TEXT NOT NULL
);
"""


def _json(value: Any) -> str:
    return canonical_json_bytes(value).decode("utf-8")


def _process_exists(process_id: int) -> bool | None:
    if process_id <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            process = ctypes.windll.kernel32.OpenProcess(0x1000, False, process_id)
            if not process:
                error = ctypes.get_last_error()
                return False if error in {0, 87, 1168} else None
            try:
                exit_code = wintypes.DWORD()
                if not ctypes.windll.kernel32.GetExitCodeProcess(process, ctypes.byref(exit_code)):
                    return None
                return int(exit_code.value) == 259  # STILL_ACTIVE
            finally:
                ctypes.windll.kernel32.CloseHandle(process)
        except (AttributeError, OSError):
            return None
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


class ObservatoryStore:
    def __init__(
        self,
        path: Path,
        *,
        read_only: bool = False,
        writer_mode: str = CONTROLLED_OFFLINE_RESEARCH_WRITER,
        fence: OwnershipFence | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = Path(path).expanduser().resolve()
        self.read_only = read_only or writer_mode == READ_ONLY_READER
        self.writer_mode = READ_ONLY_READER if self.read_only else writer_mode
        self.fence = fence
        self.clock = clock or (lambda: datetime.now(UTC))
        if self.writer_mode == COLLECTOR_FENCED_WRITER and fence is None:
            raise ValueError("collector fenced writer requires an ownership fence")
        if self.writer_mode not in {
            COLLECTOR_FENCED_WRITER,
            CONTROLLED_OFFLINE_RESEARCH_WRITER,
            MAINTENANCE_WRITER,
            READ_ONLY_READER,
        }:
            raise ValueError(f"unknown writer mode: {self.writer_mode}")
        self._connection = connect_database(
            self.path,
            timeout=5.0 if self.read_only else 30.0,
            read_only=self.read_only,
            create=self.writer_mode == CONTROLLED_OFFLINE_RESEARCH_WRITER,
        )
        self._query_connection: sqlite3.Connection | None = self._connection if self.read_only else None
        self._writer_thread = threading.get_ident()
        try:
            self._connection.execute("PRAGMA query_only = ON")
            if not self.read_only:
                self.initialize()
        except BaseException:
            self._connection.close()
            raise

    @classmethod
    def open_read_only(cls, path: Path) -> ObservatoryStore:
        return cls(path, read_only=True)

    @classmethod
    def open_collector(
        cls, path: Path, fence: OwnershipFence, *, clock: Callable[[], datetime] | None = None
    ) -> ObservatoryStore:
        return cls(path, writer_mode=COLLECTOR_FENCED_WRITER, fence=fence, clock=clock)

    @classmethod
    def open_maintenance(cls, path: Path) -> ObservatoryStore:
        """Explicitly initialize or migrate an existing, unowned database."""
        return cls(path, writer_mode=MAINTENANCE_WRITER)

    def _reject_active_collector(self) -> None:
        owner = read_authority(self._connection, now=self.clock().astimezone(UTC))
        if owner is not None and owner["state"] == "ACTIVE":
            raise PermissionError(
                f"offline writer rejected: collector generation {owner['generation']} owns this database"
            )

    @property
    def connection(self) -> sqlite3.Connection:
        """Expose queries through a database handle opened read-only."""
        if self._query_connection is None:
            self._query_connection = connect_database(self.path, read_only=True, timeout=5.0)
        return self._query_connection

    def close(self) -> None:
        try:
            if self._query_connection is not None and self._query_connection is not self._connection:
                self._query_connection.close()
        finally:
            self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _write_guard(self) -> None:
        if self.read_only:
            raise PermissionError("store is read-only")
        if threading.get_ident() != self._writer_thread:
            raise RuntimeError("single-writer store used from another thread")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        self._write_guard()
        if self._connection.in_transaction:
            raise RuntimeError("nested store write transaction")
        self._connection.execute("PRAGMA query_only = OFF")
        try:
            self._connection.execute("BEGIN IMMEDIATE")
            if self.writer_mode == COLLECTOR_FENCED_WRITER:
                if self.fence is None:
                    raise RuntimeError("collector fenced writer has no ownership fence")
                verify_fence(self._connection, self.fence, now=self.clock())
            else:
                self._reject_active_collector()
            yield self._connection
            self._connection.commit()
        except BaseException:
            self._connection.rollback()
            raise
        finally:
            self._connection.execute("PRAGMA query_only = ON")

    def initialize(self) -> None:
        with self.transaction() as connection:
            meta = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
            ).fetchone()
            if meta:
                current = connection.execute(
                    "SELECT value FROM schema_meta WHERE key='schema_version'"
                ).fetchone()
                if current is None or not str(current[0]).isdigit() or int(current[0]) > SCHEMA_VERSION:
                    raise ValueError("invalid or unsupported database schema version")
                if int(current[0]) == SCHEMA_VERSION:
                    return
                if self.writer_mode != MAINTENANCE_WRITER:
                    raise PermissionError("older database schema requires isolated maintenance")
            elif connection.execute(
                """SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT IN
                ('collector_ownership','collector_ownership_history') AND name NOT LIKE 'sqlite_%'"""
            ).fetchone():
                raise ValueError("existing database is missing its schema version")
            execute_schema(connection, SCHEMA)
            ensure_ownership_schema(connection)
            connection.execute(
                "INSERT OR REPLACE INTO schema_meta(key,value) VALUES('schema_version',?)",
                (str(SCHEMA_VERSION),),
            )
            try:
                connection.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS research_fts USING fts5(document_id UNINDEXED, title, body)"
                )
            except sqlite3.OperationalError as exc:
                if "no such module: fts5" not in str(exc).casefold():
                    raise
                fts = "UNAVAILABLE"
            else:
                fts = "AVAILABLE"
            connection.execute("INSERT OR REPLACE INTO schema_meta VALUES('fts5',?)", (fts,))

    def record_provider_request(self, request: dict[str, Any]) -> None:
        """Append one redacted network request record.

        Provider transports construct these records.  The ledger deliberately
        stores an endpoint *class*, never a URL containing query parameters or
        authorization material.
        """
        self._write_guard()
        required = {
            "request_id",
            "provider",
            "endpoint_class",
            "http_method",
            "started_at",
            "finished_at",
            "outcome",
            "record_count",
            "bytes_received",
            "retry_count",
            "rate_limit_state",
            "estimated_expenditure_usd",
            "data_quality",
        }
        if not required.issubset(request):
            raise ValueError("provider request ledger entry is incomplete")
        with self.transaction() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO provider_requests VALUES(
                ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    request["request_id"],
                    request["provider"],
                    request["endpoint_class"],
                    request["http_method"],
                    request["started_at"],
                    request["finished_at"],
                    request["outcome"],
                    request.get("status_code"),
                    request["record_count"],
                    request["bytes_received"],
                    request["retry_count"],
                    request["rate_limit_state"],
                    request["estimated_expenditure_usd"],
                    request["data_quality"],
                    _json(request.get("details", {})),
                ),
            )

    def provider_requests(self, *, provider: str | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        where = " WHERE provider=?" if provider else ""
        params: tuple[Any, ...] = (provider,) if provider else ()
        rows = self._connection.execute(
            f"SELECT * FROM provider_requests{where} ORDER BY started_at,request_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result

    def gaps(
        self, *, start: datetime | None = None, end: datetime | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if start:
            clauses.append("started_at>=?")
            params.append(iso(start))
        if end:
            clauses.append("started_at<=?")
            params.append(iso(end))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            f"SELECT * FROM data_gaps{where} ORDER BY started_at,gap_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result

    def begin_run(self, run_id: str, provider: str, started_at: datetime) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO collection_runs(run_id,provider,started_at,status) VALUES(?,?,?,'RUNNING')",
                (run_id, provider, iso(started_at)),
            )

    def finish_run(
        self,
        run_id: str,
        *,
        finished_at: datetime,
        status: str,
        inserted: int,
        duplicates: int,
        failures: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                """UPDATE collection_runs SET finished_at=?,status=?,inserted_count=?,
                duplicate_count=?,failure_count=?,details_json=? WHERE run_id=?""",
                (iso(finished_at), status, inserted, duplicates, failures, _json(details or {}), run_id),
            )

    def insert_observation(self, record: ObservationRecord) -> bool:
        self._write_guard()
        p = record.payload()
        values = (
            record.record_id,
            record.instrument,
            record.source,
            record.source_symbol,
            p["source_timestamp"],
            p["receipt_timestamp"],
            p["first_available_timestamp"],
            record.timeframe,
            record.price_basis,
            p["value"],
            record.unit,
            record.currency,
            p["bid"],
            p["ask"],
            p["open"],
            p["high"],
            p["low"],
            p["close"],
            p["volume"],
            record.market_status.value,
            record.freshness_seconds,
            record.quality.value,
            _json(p["quality_flags"]),
            record.collection_run_id,
            _json(p),
        )
        with self.transaction() as conn:
            existing = conn.execute(
                """SELECT 1 FROM observations WHERE source=? AND source_symbol=?
                AND source_timestamp=? AND timeframe=? AND price_basis=? AND value_text IS ?
                AND bid_text IS ? AND ask_text IS ? AND open_text IS ? AND high_text IS ?
                AND low_text IS ? AND close_text IS ? AND volume_text IS ?
                AND quality_flags_json=? LIMIT 1""",
                (
                    record.source,
                    record.source_symbol,
                    p["source_timestamp"],
                    record.timeframe,
                    record.price_basis,
                    p["value"],
                    p["bid"],
                    p["ask"],
                    p["open"],
                    p["high"],
                    p["low"],
                    p["close"],
                    p["volume"],
                    _json(p["quality_flags"]),
                ),
            ).fetchone()
            if existing is not None:
                return False
            cursor = conn.execute(
                """INSERT OR IGNORE INTO observations VALUES(
                ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                values,
            )
            return cursor.rowcount == 1

    def latest_successful_run(self, provider: str) -> datetime | None:
        row = self._connection.execute(
            """SELECT started_at FROM collection_runs WHERE provider=? AND status='SUCCESS'
            ORDER BY started_at DESC LIMIT 1""",
            (provider,),
        ).fetchone()
        if row is None:
            return None
        return datetime.fromisoformat(str(row["started_at"]))

    def observations(
        self,
        *,
        instrument: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        available_as_of: datetime | None = None,
        source: str | None = None,
        timeframe: str | None = None,
        price_basis: str | None = None,
        quality: str | None = None,
        after_record_id: str | None = None,
        limit: int = 10_000,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if instrument:
            clauses.append("instrument = ?")
            params.append(instrument)
        if start:
            clauses.append("source_timestamp >= ?")
            params.append(iso(start))
        if end:
            clauses.append("source_timestamp <= ?")
            params.append(iso(end))
        if available_as_of:
            clauses.append("first_available_timestamp <= ?")
            params.append(iso(available_as_of))
        if source:
            clauses.append("source = ?")
            params.append(source)
        if timeframe:
            clauses.append("timeframe = ?")
            params.append(timeframe)
        if price_basis:
            clauses.append("price_basis = ?")
            params.append(price_basis)
        if quality:
            clauses.append("quality = ?")
            params.append(quality)
        if after_record_id:
            cursor_row = self._connection.execute(
                "SELECT source_timestamp,record_id FROM observations WHERE record_id=?",
                (after_record_id,),
            ).fetchone()
            if cursor_row is None:
                raise ValueError("unknown observation cursor")
            clauses.append("(source_timestamp > ? OR (source_timestamp = ? AND record_id > ?))")
            params.extend([cursor_row["source_timestamp"], cursor_row["source_timestamp"], after_record_id])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            f"SELECT payload_json,record_id FROM observations{where} ORDER BY source_timestamp,record_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        result = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            payload["record_id"] = row["record_id"]
            result.append(payload)
        return result

    def append_observation_revision(
        self, *, record: ObservationRecord, supersedes_record_id: str, recorded_at: datetime, reason: str
    ) -> bool:
        """Append a corrected observation and immutable revision lineage."""
        self._write_guard()
        if not reason.strip():
            raise ValueError("revision reason is required")
        prior = self._connection.execute(
            "SELECT * FROM observations WHERE record_id=?", (supersedes_record_id,)
        ).fetchone()
        if prior is None:
            raise ValueError("superseded observation does not exist")
        if any(
            (
                prior["instrument"] != record.instrument,
                prior["source"] != record.source,
                prior["source_symbol"] != record.source_symbol,
                prior["source_timestamp"] != iso(record.source_timestamp),
                prior["timeframe"] != record.timeframe,
                prior["price_basis"] != record.price_basis,
            )
        ):
            raise ValueError("revision identity does not match superseded observation")
        lineage = self._connection.execute(
            "SELECT logical_observation_id,revision_number FROM observation_revisions WHERE record_id=?",
            (supersedes_record_id,),
        ).fetchone()
        logical_id = str(lineage["logical_observation_id"]) if lineage else supersedes_record_id
        revision = int(lineage["revision_number"]) + 1 if lineage else 2
        p = record.payload()
        values = (
            record.record_id,
            record.instrument,
            record.source,
            record.source_symbol,
            p["source_timestamp"],
            p["receipt_timestamp"],
            p["first_available_timestamp"],
            record.timeframe,
            record.price_basis,
            p["value"],
            record.unit,
            record.currency,
            p["bid"],
            p["ask"],
            p["open"],
            p["high"],
            p["low"],
            p["close"],
            p["volume"],
            record.market_status.value,
            record.freshness_seconds,
            record.quality.value,
            _json(p["quality_flags"]),
            record.collection_run_id,
            _json(p),
        )
        with self.transaction() as conn:
            if lineage is None:
                conn.execute(
                    "INSERT INTO observation_revisions VALUES(?,?,?,?,?,?)",
                    (
                        supersedes_record_id,
                        logical_id,
                        1,
                        None,
                        prior["receipt_timestamp"],
                        "ORIGINAL_OBSERVATION",
                    ),
                )
            inserted = conn.execute(
                "INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                values,
            )
            if inserted.rowcount != 1:
                return False
            conn.execute(
                "INSERT INTO observation_revisions VALUES(?,?,?,?,?,?)",
                (
                    record.record_id,
                    logical_id,
                    revision,
                    supersedes_record_id,
                    iso(recorded_at),
                    reason.strip(),
                ),
            )
        return True

    def observation_revision_metadata(self, record_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        if not record_ids:
            return {}
        placeholders = ",".join("?" for _ in record_ids)
        rows = self._connection.execute(
            f"SELECT * FROM observation_revisions WHERE record_id IN ({placeholders})", tuple(record_ids)
        ).fetchall()
        return {str(row["record_id"]): dict(row) for row in rows}

    def set_cursor(self, provider: str, stream: str, cursor: str, updated_at: datetime) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                """INSERT INTO provider_cursors VALUES(?,?,?,?) ON CONFLICT(provider,stream)
                DO UPDATE SET cursor=excluded.cursor,updated_at=excluded.updated_at""",
                (provider, stream, cursor, iso(updated_at)),
            )

    def get_cursor(self, provider: str, stream: str = "DEFAULT") -> str | None:
        row = self._connection.execute(
            "SELECT cursor FROM provider_cursors WHERE provider=? AND stream=?", (provider, stream)
        ).fetchone()
        return None if row is None else str(row["cursor"])

    def record_gap(
        self,
        *,
        gap_id: str,
        provider: str,
        instrument: str | None,
        started_at: datetime,
        ended_at: datetime | None,
        reason: str,
        recorded_at: datetime,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO data_gaps VALUES(?,?,?,?,?,?,?,?)",
                (
                    gap_id,
                    provider,
                    instrument,
                    iso(started_at),
                    None if ended_at is None else iso(ended_at),
                    reason,
                    iso(recorded_at),
                    _json(details or {}),
                ),
            )

    def close_open_gaps(self, provider: str, *, ended_at: datetime) -> int:
        """Close durable provider outages only after a successful available response."""
        self._write_guard()
        with self.transaction() as conn:
            cursor = conn.execute(
                "UPDATE data_gaps SET ended_at=? WHERE provider=? AND ended_at IS NULL",
                (iso(ended_at), provider),
            )
            return int(cursor.rowcount)

    def append_relationship(self, record: RelationshipRecord) -> bool:
        self._write_guard()
        p = record.payload()
        with self.transaction() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO relationships VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    record.record_id,
                    record.kind.value,
                    record.left_instrument,
                    record.right_instrument,
                    p["as_of"],
                    p["available_at"],
                    record.window,
                    record.sample_count,
                    record.algorithm_version,
                    p["value"],
                    record.classification,
                    record.quality.value,
                    _json(p["source_observation_ids"]),
                    _json(p),
                ),
            )
            return cursor.rowcount == 1

    def relationships(
        self, *, as_of: datetime | None = None, kind: str | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if as_of:
            clauses.extend(["as_of <= ?", "available_at <= ?"])
            params.extend([iso(as_of), iso(as_of)])
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            f"SELECT payload_json,record_id FROM relationships{where} ORDER BY as_of,record_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [{**json.loads(row["payload_json"]), "record_id": row["record_id"]} for row in rows]

    def append_node(self, node: GraphNode) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO graph_nodes VALUES(?,?,?,?,?,?,?)",
                (
                    node.node_id,
                    iso(node.valid_from),
                    iso(node.recorded_at),
                    node.node_type,
                    node.natural_key,
                    node.label,
                    _json(node.attributes),
                ),
            )

    def append_edge(self, edge: GraphEdge) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO graph_edges VALUES(?,?,?,?,?,?,?,?)",
                (
                    edge.edge_id,
                    edge.edge_type,
                    edge.from_node_id,
                    edge.to_node_id,
                    iso(edge.valid_from),
                    iso(edge.recorded_at),
                    edge.relationship_record_id,
                    _json(edge.attributes),
                ),
            )

    def graph_snapshot(self, *, valid_at: datetime, known_at: datetime | None = None) -> dict[str, Any]:
        known = valid_at if known_at is None else known_at
        params = (iso(valid_at), iso(known))
        nodes = [
            dict(row)
            for row in self._connection.execute(
                """SELECT * FROM graph_nodes WHERE valid_from<=? AND recorded_at<=?
            ORDER BY node_type,natural_key,valid_from,recorded_at""",
                params,
            )
        ]
        edges = [
            dict(row)
            for row in self._connection.execute(
                """SELECT * FROM graph_edges WHERE valid_from<=? AND recorded_at<=?
            ORDER BY edge_type,from_node_id,to_node_id,valid_from,recorded_at""",
                params,
            )
        ]
        for row in nodes:
            row["attributes"] = json.loads(row.pop("attributes_json"))
        for row in edges:
            row["attributes"] = json.loads(row.pop("attributes_json"))
        return {"valid_at": iso(valid_at), "known_at": iso(known), "nodes": nodes, "edges": edges}

    def register_event(
        self,
        *,
        event_id: str,
        event_type: str,
        observed_at: datetime,
        available_at: datetime,
        registered_at: datetime,
        input_snapshot: dict[str, Any],
        eligibility_version: str,
        horizons_seconds: Sequence[int],
    ) -> None:
        self._write_guard()
        if available_at > registered_at:
            raise ValueError("event cannot be registered before it was available")
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO prospective_events VALUES(?,?,?,?,?,?,?,'PENDING_OUTCOME')",
                (
                    event_id,
                    event_type,
                    iso(observed_at),
                    iso(available_at),
                    iso(registered_at),
                    _json(input_snapshot),
                    eligibility_version,
                ),
            )
            conn.execute(
                "INSERT INTO event_state_history VALUES(?,?,?,?,?)",
                (event_id, "REGISTERED", iso(registered_at), "EVENT_REGISTERED", "{}"),
            )
            conn.execute(
                "INSERT INTO event_state_history VALUES(?,?,?,?,?)",
                (event_id, "PENDING_OUTCOME", iso(registered_at), "OUTCOMES_SCHEDULED", "{}"),
            )
            for horizon in sorted(set(horizons_seconds)):
                if horizon <= 0:
                    raise ValueError("outcome horizons must be positive")
                matures = datetime.fromtimestamp(observed_at.timestamp() + horizon, tz=UTC)
                conn.execute(
                    "INSERT INTO prospective_outcomes VALUES(?,?,?,'PENDING',NULL,NULL,NULL,'{}')",
                    (event_id, horizon, iso(matures)),
                )

    def pending_outcomes(self, as_of: datetime) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in self._connection.execute(
                """SELECT o.*,e.event_type,e.observed_at,e.input_snapshot_json
            FROM prospective_outcomes o JOIN prospective_events e USING(event_id)
            WHERE o.status='PENDING' AND o.matures_at<=? ORDER BY o.matures_at,o.event_id""",
                (iso(as_of),),
            )
        ]

    def complete_outcome(
        self,
        *,
        event_id: str,
        horizon_seconds: int,
        evaluated_at: datetime,
        status: str,
        value: Decimal | None,
        quality: DataQuality,
        details: dict[str, Any],
    ) -> None:
        self._write_guard()
        with self.transaction() as conn:
            pending = conn.execute(
                "SELECT matures_at,status FROM prospective_outcomes WHERE event_id=? AND horizon_seconds=?",
                (event_id, horizon_seconds),
            ).fetchone()
            if pending is None:
                raise ValueError("prospective outcome does not exist")
            if pending["status"] != "PENDING":
                raise ValueError("prospective outcome is not pending")
            if iso(evaluated_at) < pending["matures_at"]:
                raise ValueError("prospective outcome has not matured")
            value_text = None if value is None else format(value, "f")
            conn.execute(
                """UPDATE prospective_outcomes SET status=?,evaluated_at=?,value_text=?,quality=?,details_json=?
                WHERE event_id=? AND horizon_seconds=? AND status='PENDING'""",
                (
                    status,
                    iso(evaluated_at),
                    value_text,
                    quality.value,
                    _json(details),
                    event_id,
                    horizon_seconds,
                ),
            )
            remaining = conn.execute(
                "SELECT COUNT(*) AS n FROM prospective_outcomes WHERE event_id=? AND status='PENDING'",
                (event_id,),
            ).fetchone()["n"]
            next_state = "MATURE" if remaining == 0 else "PARTIALLY_MATURE"
            conn.execute("UPDATE prospective_events SET status=? WHERE event_id=?", (next_state, event_id))
            conn.execute(
                "INSERT OR IGNORE INTO event_state_history VALUES(?,?,?,?,?)",
                (
                    event_id,
                    next_state,
                    iso(evaluated_at),
                    "OUTCOME_EVALUATED",
                    _json(
                        {
                            "horizon_seconds": horizon_seconds,
                            "outcome_status": status,
                        }
                    ),
                ),
            )

    def event_history(
        self, *, event_id: str | None = None, known_at: datetime | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if event_id:
            clauses.append("event_id=?")
            params.append(event_id)
        if known_at:
            clauses.append("recorded_at<=?")
            params.append(iso(known_at))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            f"SELECT * FROM event_state_history{where} ORDER BY recorded_at,"
            "CASE state WHEN 'REGISTERED' THEN 0 WHEN 'PENDING_OUTCOME' THEN 1 ELSE 2 END,event_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result

    def heartbeat(
        self,
        *,
        service_id: str,
        process_id: int,
        started_at: datetime,
        heartbeat_at: datetime,
        state: str,
        metrics: dict[str, Any],
    ) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                """INSERT INTO service_heartbeats VALUES(?,?,?,?,?,?) ON CONFLICT(service_id)
                DO UPDATE SET process_id=excluded.process_id,started_at=excluded.started_at,
                heartbeat_at=excluded.heartbeat_at,
                state=excluded.state,metrics_json=excluded.metrics_json""",
                (service_id, process_id, iso(started_at), iso(heartbeat_at), state, _json(metrics)),
            )

    def service_status(self, service_id: str = "RAGNATELA_COLLECTOR") -> dict[str, Any]:
        row = self._connection.execute(
            "SELECT * FROM service_heartbeats WHERE service_id=?", (service_id,)
        ).fetchone()
        if row is None:
            result: dict[str, Any] = {"service_id": service_id, "state": "NOT_STARTED"}
        else:
            result = dict(row)
            result["metrics"] = json.loads(result.pop("metrics_json"))
        ownership_table = self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='collector_ownership'"
        ).fetchone()
        ownership = (
            self._connection.execute(
                """SELECT owner_id,generation,process_id,acquired_at,heartbeat_at,
            stale_seconds,state,released_at FROM collector_ownership WHERE singleton_id=1"""
            ).fetchone()
            if ownership_table
            else None
        )
        if ownership is not None:
            owner = dict(ownership)
            heartbeat = datetime.fromisoformat(str(owner["heartbeat_at"]))
            age = (datetime.now(UTC) - heartbeat).total_seconds()
            process_alive = _process_exists(int(owner["process_id"]))
            owner["heartbeat_age_seconds"] = round(age, 6)
            owner["process_alive"] = process_alive
            result["ownership"] = owner
            if owner["state"] == "ACTIVE":
                if process_alive is False:
                    result["effective_state"] = "CRASHED"
                elif age >= float(owner["stale_seconds"]):
                    result["effective_state"] = "STALE"
                elif result.get("state") not in {"STARTING", "RUNNING", "STOP_REQUESTED", "FINAL_CHECKPOINT"}:
                    result["effective_state"] = "UNKNOWN"
                else:
                    result["effective_state"] = result["state"]
            else:
                result["effective_state"] = result.get("state", "UNKNOWN")
        return result

    def add_research_document(
        self, *, document_id: str, title: str, body: str, source_ref: str, recorded_at: datetime, sha256: str
    ) -> None:
        self._write_guard()
        with self.transaction() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO research_documents VALUES(?,?,?,?,?,?)",
                (document_id, title, body, source_ref, iso(recorded_at), sha256),
            )
            fts = conn.execute("SELECT value FROM schema_meta WHERE key='fts5'").fetchone()
            if fts and fts["value"] == "AVAILABLE":
                conn.execute("DELETE FROM research_fts WHERE document_id=?", (document_id,))
                conn.execute("INSERT INTO research_fts VALUES(?,?,?)", (document_id, title, body))

    def search_documents(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        fts = self._connection.execute("SELECT value FROM schema_meta WHERE key='fts5'").fetchone()
        if fts and fts["value"] == "AVAILABLE":
            rows = self._connection.execute(
                """SELECT d.* FROM research_fts f JOIN research_documents d USING(document_id)
                WHERE research_fts MATCH ? ORDER BY rank LIMIT ?""",
                (query, limit),
            ).fetchall()
        else:
            pattern = f"%{query}%"
            rows = self._connection.execute(
                "SELECT * FROM research_documents WHERE title LIKE ? OR body LIKE ? ORDER BY recorded_at LIMIT ?",
                (pattern, pattern, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def integrity_check(self) -> str:
        return str(self._connection.execute("PRAGMA integrity_check").fetchone()[0])

    def backup(self, destination: Path) -> Path:
        target = Path(destination).expanduser().resolve()
        guard = nullcontext() if self.read_only else self.transaction()
        with guard, staged_database(target) as staged:
            with (
                closing(connect_database(self.path, read_only=True, timeout=5.0)) as source,
                closing(sqlite3.connect(staged)) as output,
            ):
                output.row_factory = sqlite3.Row
                source.backup(output)
                output.execute("PRAGMA journal_mode = DELETE")
                moment = self.clock().astimezone(UTC)
                row = read_authority(output, now=moment)
                retire_snapshot_authority(output, row)
                manifest = _backup_manifest(read_authority(output, now=moment))
                output.execute(
                    """CREATE TABLE ragnatela_backup_manifest (
                    singleton_id INTEGER PRIMARY KEY CHECK(singleton_id=1), payload TEXT NOT NULL)"""
                )
                output.execute("INSERT INTO ragnatela_backup_manifest VALUES(1,?)", (manifest,))
                output.commit()
            publish_new(staged, target)
        return target

    @staticmethod
    def restore(*, backup: Path, destination: Path) -> Path:
        source = Path(backup).expanduser().resolve()
        target = Path(destination).expanduser().resolve()
        if target.exists():
            raise PermissionError("restore requires a new database identity")
        with staged_database(target) as staged:
            with (
                closing(connect_database(source, read_only=True, timeout=5.0)) as original,
                closing(sqlite3.connect(staged)) as output,
            ):
                output.row_factory = sqlite3.Row
                original.backup(output)
                output.execute("PRAGMA journal_mode = WAL")
                output.execute("PRAGMA synchronous = FULL")
                output.execute("BEGIN IMMEDIATE")
                if output.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("backup integrity check failed")
                table = output.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ragnatela_backup_manifest'"
                ).fetchone()
                if table is None:
                    raise ValueError("backup ownership manifest is missing")
                entries = output.execute(
                    "SELECT singleton_id,payload FROM ragnatela_backup_manifest"
                ).fetchall()
                output.execute("DROP TABLE ragnatela_backup_manifest")
                row = read_authority(output, now=datetime.now(UTC))
                if len(entries) != 1 or tuple(entries[0]) != (1, _backup_manifest(row)):
                    raise ValueError("backup ownership manifest contradicts snapshot authority")
                output.execute(
                    "INSERT OR REPLACE INTO schema_meta VALUES('restored_state_identity',?)", (uuid4().hex,)
                )
                retire_snapshot_authority(output, row)
                output.commit()
            publish_new(staged, target)
        return target

    @staticmethod
    def is_restored_snapshot(path: Path) -> bool:
        if not path.exists():
            return False
        with ObservatoryStore.open_read_only(path) as store:
            connection = store.connection
            meta = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
            ).fetchone()
            return (
                meta is not None
                and connection.execute(
                    "SELECT 1 FROM schema_meta WHERE key='restored_state_identity'"
                ).fetchone()
                is not None
            )


def _backup_manifest(row: sqlite3.Row | None) -> str:
    authority = None if row is None else sha256(canonical_json_bytes(dict(row))).hexdigest()
    return canonical_json_bytes({"schema": _BACKUP_SCHEMA, "authority_sha256": authority}).decode("utf-8")


__all__ = [
    "COLLECTOR_FENCED_WRITER",
    "CONTROLLED_OFFLINE_RESEARCH_WRITER",
    "READ_ONLY_READER",
    "SCHEMA_VERSION",
    "ObservatoryStore",
]
