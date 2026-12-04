"""Deterministic local health alerts; no network notification service is used."""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_contracts import iso, utc
from ragnatela.observatory_storage import ObservatoryStore


def evaluate_operational_health(store: ObservatoryStore, *, now: datetime,
                                heartbeat_stale_seconds: int = 120,
                                minimum_disk_free_bytes: int = 1_073_741_824,
                                database_path: Path | None = None) -> list[dict[str, Any]]:
    moment = utc(now)
    alerts: list[dict[str, Any]] = []
    status = store.service_status()
    if status["state"] == "NOT_STARTED":
        alerts.append(_alert("COLLECTOR_STOPPED", "CRITICAL", moment, {"state": "NOT_STARTED"}))
    elif "heartbeat_at" in status:
        heartbeat = datetime.fromisoformat(str(status["heartbeat_at"]))
        age = (moment - heartbeat).total_seconds()
        if age > heartbeat_stale_seconds:
            alerts.append(_alert("STALE_HEARTBEAT", "CRITICAL", moment, {"age_seconds": age}))
    failures = store.connection.execute(
        "SELECT COUNT(*) FROM provider_requests WHERE outcome NOT IN ('SUCCESS','NOT_MODIFIED')"
    ).fetchone()[0]
    if failures:
        alerts.append(_alert("PROVIDER_FAILURE", "WARNING", moment, {"failure_count": failures}))
    open_gaps = store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0]
    if open_gaps:
        alerts.append(_alert("OPEN_DATA_GAP", "WARNING", moment, {"gap_count": open_gaps}))
    if store.integrity_check() != "ok":
        alerts.append(_alert("DATABASE_INTEGRITY_FAILURE", "CRITICAL", moment, {}))
    pending = store.connection.execute(
        "SELECT COUNT(*) FROM prospective_outcomes WHERE status='PENDING' AND matures_at<=?", (iso(moment),)
    ).fetchone()[0]
    if pending:
        alerts.append(_alert("OUTCOME_BACKLOG", "WARNING", moment, {"mature_pending_count": pending}))
    if database_path:
        import shutil
        free = shutil.disk_usage(Path(database_path).resolve().parent).free
        if free < minimum_disk_free_bytes:
            alerts.append(_alert("DISK_EXHAUSTION_RISK", "CRITICAL", moment, {"free_bytes": free}))
    return alerts


def persist_alerts(store: ObservatoryStore, alerts: list[dict[str, Any]]) -> int:
    store._write_guard()
    inserted = 0
    for alert in alerts:
        cursor = store.connection.execute(
            "INSERT OR IGNORE INTO operational_alerts VALUES(?,?,?,?,?,?)",
            (alert["alert_id"], alert["alert_type"], alert["severity"], alert["detected_at"],
             alert["status"], canonical_json_bytes(alert["evidence"]).decode("utf-8")),
        )
        inserted += int(cursor.rowcount == 1)
    store.connection.commit()
    return inserted


def _alert(alert_type: str, severity: str, detected_at: datetime,
           evidence: dict[str, Any]) -> dict[str, Any]:
    content = {"alert_type": alert_type, "severity": severity,
               "detected_at": iso(detected_at), "evidence": evidence}
    return {**content, "alert_id": sha256(canonical_json_bytes(content)).hexdigest(),
            "status": "OPEN"}


__all__ = ["evaluate_operational_health", "persist_alerts"]
