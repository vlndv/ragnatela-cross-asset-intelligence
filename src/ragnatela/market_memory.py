"""Bounded, bitemporal read service over RAGNATELA-owned persistence."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from ragnatela.observatory_contracts import iso, utc
from ragnatela.observatory_storage import ObservatoryStore

MARKET_MEMORY_SCHEMA = "RAGNATELA_MARKET_MEMORY_V1"
MAX_PAGE_SIZE = 500


class VersionSelection(str, Enum):
    AS_KNOWN = "AS_KNOWN"
    LATEST = "LATEST"
    ALL = "ALL"


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservationQuery:
    instrument: str | None = None
    timeframe: str | None = None
    source: str | None = None
    price_basis: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    known_at: datetime | None = None
    quality: str | None = None
    version: VersionSelection = VersionSelection.AS_KNOWN
    limit: int = 100
    after_record_id: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.limit <= MAX_PAGE_SIZE:
            raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}")
        for name in ("start", "end", "known_at"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, utc(value))
        if self.start and self.end and self.end < self.start:
            raise ValueError("query end precedes start")


class MarketMemory:
    """Read-only service; consumers never receive a SQLite connection."""

    def __init__(self, store: ObservatoryStore) -> None:
        self._store = store

    def observations(self, query: ObservationQuery) -> dict[str, Any]:
        requested = self._store.observations(
            instrument=query.instrument,
            start=query.start,
            end=query.end,
            available_as_of=query.known_at,
            source=query.source,
            timeframe=query.timeframe,
            price_basis=query.price_basis,
            quality=query.quality,
            after_record_id=query.after_record_id,
            limit=query.limit + 1,
        )
        record_ids = [str(row["record_id"]) for row in requested]
        metadata = self._store.observation_revision_metadata(record_ids)
        if query.version is not VersionSelection.ALL:
            requested = self._select_versions(requested, metadata, query)
        has_more = len(requested) > query.limit
        page = requested[:query.limit]
        for row in page:
            revision = metadata.get(str(row["record_id"]))
            row["revision"] = ({
                "logical_observation_id": revision["logical_observation_id"],
                "revision_number": revision["revision_number"],
                "supersedes_record_id": revision["supersedes_record_id"],
                "correction_recorded_at": revision["correction_recorded_at"],
                "reason": revision["reason"],
            } if revision else {
                "logical_observation_id": row["record_id"],
                "revision_number": 1,
                "supersedes_record_id": None,
                "correction_recorded_at": row["receipt_timestamp"],
                "reason": "ORIGINAL_OBSERVATION",
            })
        return {
            "schema": MARKET_MEMORY_SCHEMA,
            "query": self._query_payload(query),
            "availability": "AVAILABLE" if page else "NO_MATCHING_OBSERVATIONS",
            "observations": page,
            "page": {
                "limit": query.limit,
                "returned": len(page),
                "has_more": has_more,
                "next_after_record_id": page[-1]["record_id"] if has_more and page else None,
            },
        }

    def snapshot_observations(self, *, valid_as_of: datetime, known_at: datetime,
                              limit: int = 10_000) -> list[dict[str, Any]]:
        """Internal bounded projection used by deterministic snapshot construction."""
        rows = self._store.observations(
            end=valid_as_of, available_as_of=known_at, limit=limit,
        )
        metadata = self._store.observation_revision_metadata([str(row["record_id"]) for row in rows])
        query = ObservationQuery(end=valid_as_of, known_at=known_at)
        return self._select_versions(rows, metadata, query)

    @staticmethod
    def _select_versions(rows: list[dict[str, Any]], metadata: dict[str, dict[str, Any]],
                         query: ObservationQuery) -> list[dict[str, Any]]:
        cutoff = iso(query.known_at) if query.known_at else None
        selected: dict[str, tuple[int, dict[str, Any]]] = {}
        for row in rows:
            revision = metadata.get(str(row["record_id"]))
            if revision and cutoff and revision["correction_recorded_at"] > cutoff:
                continue
            logical = str(revision["logical_observation_id"]) if revision else str(row["record_id"])
            number = int(revision["revision_number"]) if revision else 1
            current = selected.get(logical)
            if current is None or number > current[0]:
                selected[logical] = (number, row)
        return sorted((item[1] for item in selected.values()),
                      key=lambda row: (str(row["source_timestamp"]), str(row["record_id"])))

    @staticmethod
    def _query_payload(query: ObservationQuery) -> dict[str, Any]:
        return {
            "instrument": query.instrument,
            "timeframe": query.timeframe,
            "source": query.source,
            "price_basis": query.price_basis,
            "start": iso(query.start) if query.start else None,
            "end": iso(query.end) if query.end else None,
            "known_at": iso(query.known_at) if query.known_at else None,
            "quality": query.quality,
            "version": query.version.value,
            "limit": query.limit,
            "after_record_id": query.after_record_id,
        }


__all__ = ["MARKET_MEMORY_SCHEMA", "MAX_PAGE_SIZE", "MarketMemory", "ObservationQuery", "VersionSelection"]
