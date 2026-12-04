"""SQLite operational store with append-only analytical history.

The collector is the sole writer. Dashboards use :meth:`open_read_only` and
never own the collector lifecycle.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import shutil
import sqlite3
import threading
from typing import Any, Iterator, Sequence

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_contracts import (
    DataQuality, GraphEdge, GraphNode, ObservationRecord, RelationshipRecord, iso,
)


SCHEMA_VERSION = 1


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
"""


def _json(value: Any) -> str:
    return canonical_json_bytes(value).decode("utf-8")


class ObservatoryStore:
    def __init__(self, path: Path, *, read_only: bool = False) -> None:
        self.path = Path(path).expanduser().resolve()
        self.read_only = read_only
        if read_only:
            uri = f"file:{self.path.as_posix()}?mode=ro"
            self.connection = sqlite3.connect(uri, uri=True, timeout=5.0)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(self.path, timeout=30.0)
        self.connection.row_factory = sqlite3.Row
        self._writer_thread = threading.get_ident()
        self.connection.execute("PRAGMA foreign_keys = ON")
        if not read_only:
            self.connection.execute("PRAGMA journal_mode = WAL")
            self.connection.execute("PRAGMA synchronous = FULL")
            self.initialize()

    @classmethod
    def open_read_only(cls, path: Path) -> "ObservatoryStore":
        return cls(path, read_only=True)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "ObservatoryStore":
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
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            yield self.connection
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def initialize(self) -> None:
        self._write_guard()
        self.connection.executescript(SCHEMA)
        self.connection.execute(
            "INSERT OR IGNORE INTO schema_meta(key, value) VALUES('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        current = int(self.connection.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()["value"])
        if current > SCHEMA_VERSION:
            raise ValueError("database schema is newer than this RAGNATELA build")
        if current < 0:
            raise ValueError("invalid database schema version")
        # Version zero was an internal pre-release database with the same core
        # tables but no durable version marker. Its migration is metadata-only.
        if current == 0:
            self.connection.execute(
                "UPDATE schema_meta SET value=? WHERE key='schema_version'",
                (str(SCHEMA_VERSION),),
            )
        try:
            self.connection.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS research_fts USING fts5(document_id UNINDEXED, title, body)"
            )
            self.connection.execute(
                "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('fts5', 'AVAILABLE')"
            )
        except sqlite3.OperationalError:
            self.connection.execute(
                "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('fts5', 'UNAVAILABLE')"
            )
        self.connection.commit()

    def begin_run(self, run_id: str, provider: str, started_at: datetime) -> None:
        self._write_guard()
        self.connection.execute(
            "INSERT INTO collection_runs(run_id,provider,started_at,status) VALUES(?,?,?,'RUNNING')",
            (run_id, provider, iso(started_at)),
        )
        self.connection.commit()

    def finish_run(self, run_id: str, *, finished_at: datetime, status: str,
                   inserted: int, duplicates: int, failures: int,
                   details: dict[str, Any] | None = None) -> None:
        self._write_guard()
        self.connection.execute(
            """UPDATE collection_runs SET finished_at=?,status=?,inserted_count=?,
            duplicate_count=?,failure_count=?,details_json=? WHERE run_id=?""",
            (iso(finished_at), status, inserted, duplicates, failures, _json(details or {}), run_id),
        )
        self.connection.commit()

    def insert_observation(self, record: ObservationRecord) -> bool:
        self._write_guard()
        p = record.payload()
        values = (
            record.record_id, record.instrument, record.source, record.source_symbol,
            p["source_timestamp"], p["receipt_timestamp"], p["first_available_timestamp"],
            record.timeframe, record.price_basis, p["value"], record.unit, record.currency,
            p["bid"], p["ask"], p["open"], p["high"], p["low"], p["close"], p["volume"],
            record.market_status.value, record.freshness_seconds, record.quality.value,
            _json(p["quality_flags"]), record.collection_run_id, _json(p),
        )
        cursor = self.connection.execute(
            """INSERT OR IGNORE INTO observations VALUES(
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values,
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def observations(self, *, instrument: str | None = None,
                     start: datetime | None = None, end: datetime | None = None,
                     available_as_of: datetime | None = None,
                     limit: int = 10_000) -> list[dict[str, Any]]:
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
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.connection.execute(
            f"SELECT payload_json,record_id FROM observations{where} ORDER BY source_timestamp,record_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        result = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            payload["record_id"] = row["record_id"]
            result.append(payload)
        return result

    def set_cursor(self, provider: str, stream: str, cursor: str, updated_at: datetime) -> None:
        self._write_guard()
        self.connection.execute(
            """INSERT INTO provider_cursors VALUES(?,?,?,?) ON CONFLICT(provider,stream)
            DO UPDATE SET cursor=excluded.cursor,updated_at=excluded.updated_at""",
            (provider, stream, cursor, iso(updated_at)),
        )
        self.connection.commit()

    def get_cursor(self, provider: str, stream: str = "DEFAULT") -> str | None:
        row = self.connection.execute(
            "SELECT cursor FROM provider_cursors WHERE provider=? AND stream=?", (provider, stream)
        ).fetchone()
        return None if row is None else str(row["cursor"])

    def record_gap(self, *, gap_id: str, provider: str, instrument: str | None,
                   started_at: datetime, ended_at: datetime | None, reason: str,
                   recorded_at: datetime, details: dict[str, Any] | None = None) -> None:
        self._write_guard()
        self.connection.execute(
            "INSERT OR IGNORE INTO data_gaps VALUES(?,?,?,?,?,?,?,?)",
            (gap_id, provider, instrument, iso(started_at), None if ended_at is None else iso(ended_at),
             reason, iso(recorded_at), _json(details or {})),
        )
        self.connection.commit()

    def append_relationship(self, record: RelationshipRecord) -> bool:
        self._write_guard()
        p = record.payload()
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO relationships VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record.record_id, record.kind.value, record.left_instrument, record.right_instrument,
             p["as_of"], p["available_at"], record.window, record.sample_count,
             record.algorithm_version, p["value"], record.classification, record.quality.value,
             _json(p["source_observation_ids"]), _json(p)),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def relationships(self, *, as_of: datetime | None = None, kind: str | None = None,
                      limit: int = 1000) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if as_of:
            clauses.extend(["as_of <= ?", "available_at <= ?"])
            params.extend([iso(as_of), iso(as_of)])
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.connection.execute(
            f"SELECT payload_json,record_id FROM relationships{where} ORDER BY as_of,record_id LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [{**json.loads(row["payload_json"]), "record_id": row["record_id"]} for row in rows]

    def append_node(self, node: GraphNode) -> None:
        self._write_guard()
        self.connection.execute(
            "INSERT OR IGNORE INTO graph_nodes VALUES(?,?,?,?,?,?,?)",
            (node.node_id, iso(node.valid_from), iso(node.recorded_at), node.node_type,
             node.natural_key, node.label, _json(node.attributes)),
        )
        self.connection.commit()

    def append_edge(self, edge: GraphEdge) -> None:
        self._write_guard()
        self.connection.execute(
            "INSERT OR IGNORE INTO graph_edges VALUES(?,?,?,?,?,?,?,?)",
            (edge.edge_id, edge.edge_type, edge.from_node_id, edge.to_node_id,
             iso(edge.valid_from), iso(edge.recorded_at), edge.relationship_record_id,
             _json(edge.attributes)),
        )
        self.connection.commit()

    def graph_snapshot(self, *, valid_at: datetime, known_at: datetime | None = None) -> dict[str, Any]:
        known = valid_at if known_at is None else known_at
        params = (iso(valid_at), iso(known))
        nodes = [dict(row) for row in self.connection.execute(
            """SELECT * FROM graph_nodes WHERE valid_from<=? AND recorded_at<=?
            ORDER BY node_type,natural_key,valid_from,recorded_at""", params
        )]
        edges = [dict(row) for row in self.connection.execute(
            """SELECT * FROM graph_edges WHERE valid_from<=? AND recorded_at<=?
            ORDER BY edge_type,from_node_id,to_node_id,valid_from,recorded_at""", params
        )]
        for row in nodes:
            row["attributes"] = json.loads(row.pop("attributes_json"))
        for row in edges:
            row["attributes"] = json.loads(row.pop("attributes_json"))
        return {"valid_at": iso(valid_at), "known_at": iso(known), "nodes": nodes, "edges": edges}

    def register_event(self, *, event_id: str, event_type: str, observed_at: datetime,
                       available_at: datetime, registered_at: datetime,
                       input_snapshot: dict[str, Any], eligibility_version: str,
                       horizons_seconds: Sequence[int]) -> None:
        self._write_guard()
        if available_at > registered_at:
            raise ValueError("event cannot be registered before it was available")
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO prospective_events VALUES(?,?,?,?,?,?,?,'PENDING')",
                (event_id, event_type, iso(observed_at), iso(available_at), iso(registered_at),
                 _json(input_snapshot), eligibility_version),
            )
            for horizon in sorted(set(horizons_seconds)):
                if horizon <= 0:
                    raise ValueError("outcome horizons must be positive")
                matures = datetime.fromtimestamp(observed_at.timestamp() + horizon, tz=timezone.utc)
                conn.execute(
                    "INSERT INTO prospective_outcomes VALUES(?,?,?,'PENDING',NULL,NULL,NULL,'{}')",
                    (event_id, horizon, iso(matures)),
                )

    def pending_outcomes(self, as_of: datetime) -> list[dict[str, Any]]:
        return [dict(row) for row in self.connection.execute(
            """SELECT o.*,e.event_type,e.observed_at,e.input_snapshot_json
            FROM prospective_outcomes o JOIN prospective_events e USING(event_id)
            WHERE o.status='PENDING' AND o.matures_at<=? ORDER BY o.matures_at,o.event_id""",
            (iso(as_of),),
        )]

    def complete_outcome(self, *, event_id: str, horizon_seconds: int, evaluated_at: datetime,
                         status: str, value: Decimal | None, quality: DataQuality,
                         details: dict[str, Any]) -> None:
        self._write_guard()
        value_text = None if value is None else format(value, "f")
        self.connection.execute(
            """UPDATE prospective_outcomes SET status=?,evaluated_at=?,value_text=?,quality=?,details_json=?
            WHERE event_id=? AND horizon_seconds=? AND status='PENDING'""",
            (status, iso(evaluated_at), value_text, quality.value, _json(details), event_id, horizon_seconds),
        )
        remaining = self.connection.execute(
            "SELECT COUNT(*) AS n FROM prospective_outcomes WHERE event_id=? AND status='PENDING'",
            (event_id,),
        ).fetchone()["n"]
        if remaining == 0:
            self.connection.execute("UPDATE prospective_events SET status='MATURED' WHERE event_id=?", (event_id,))
        self.connection.commit()

    def heartbeat(self, *, service_id: str, process_id: int, started_at: datetime,
                  heartbeat_at: datetime, state: str, metrics: dict[str, Any]) -> None:
        self._write_guard()
        self.connection.execute(
            """INSERT INTO service_heartbeats VALUES(?,?,?,?,?,?) ON CONFLICT(service_id)
            DO UPDATE SET process_id=excluded.process_id,heartbeat_at=excluded.heartbeat_at,
            state=excluded.state,metrics_json=excluded.metrics_json""",
            (service_id, process_id, iso(started_at), iso(heartbeat_at), state, _json(metrics)),
        )
        self.connection.commit()

    def service_status(self, service_id: str = "RAGNATELA_COLLECTOR") -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT * FROM service_heartbeats WHERE service_id=?", (service_id,)
        ).fetchone()
        if row is None:
            return {"service_id": service_id, "state": "NOT_STARTED"}
        result = dict(row)
        result["metrics"] = json.loads(result.pop("metrics_json"))
        return result

    def add_research_document(self, *, document_id: str, title: str, body: str,
                              source_ref: str, recorded_at: datetime, sha256: str) -> None:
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
        fts = self.connection.execute("SELECT value FROM schema_meta WHERE key='fts5'").fetchone()
        if fts and fts["value"] == "AVAILABLE":
            rows = self.connection.execute(
                """SELECT d.* FROM research_fts f JOIN research_documents d USING(document_id)
                WHERE research_fts MATCH ? ORDER BY rank LIMIT ?""", (query, limit)
            ).fetchall()
        else:
            pattern = f"%{query}%"
            rows = self.connection.execute(
                "SELECT * FROM research_documents WHERE title LIKE ? OR body LIKE ? ORDER BY recorded_at LIMIT ?",
                (pattern, pattern, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def integrity_check(self) -> str:
        return str(self.connection.execute("PRAGMA integrity_check").fetchone()[0])

    def backup(self, destination: Path) -> Path:
        self._write_guard()
        target = Path(destination).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        output = sqlite3.connect(target)
        try:
            self.connection.backup(output)
        finally:
            output.close()
        return target

    @staticmethod
    def restore(*, backup: Path, destination: Path) -> Path:
        source = Path(backup).expanduser().resolve()
        target = Path(destination).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".restore")
        shutil.copy2(source, temporary)
        conn = sqlite3.connect(temporary)
        try:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            conn.close()
        if result != "ok":
            temporary.unlink(missing_ok=True)
            raise ValueError("backup integrity check failed")
        temporary.replace(target)
        return target


__all__ = ["ObservatoryStore", "SCHEMA_VERSION"]
