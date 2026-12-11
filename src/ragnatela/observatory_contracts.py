"""Versioned contracts for the local-first observatory boundary.

These records are deliberately separate from the certified V1 numerical
contracts.  They describe persistence and operations; they never authorize a
trade or silently reinterpret unavailable data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Any

from ragnatela.canonical import canonical_json_bytes


OBSERVATION_SCHEMA = "RAGNATELA_OBSERVATION_V2"
RELATIONSHIP_SCHEMA = "RAGNATELA_RELATIONSHIP_MEMORY_V1"
GRAPH_SCHEMA = "RAGNATELA_TEMPORAL_GRAPH_V1"


def utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("numeric values must be finite Decimal instances")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def fingerprint(domain: str, payload: dict[str, Any]) -> str:
    return sha256(canonical_json_bytes({"domain": domain, "payload": payload})).hexdigest()


class NonRetryableCollectionError(RuntimeError):
    """A collection boundary cannot be replayed safely; persist its failure."""


class DataQuality(str, Enum):
    QUALIFIED = "QUALIFIED"
    PARTIAL = "PARTIAL"
    STALE = "STALE"
    MISSING = "MISSING"
    REJECTED = "REJECTED"
    UNSUPPORTED = "UNSUPPORTED"


class MarketStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class RelationshipKind(str, Enum):
    CORRELATION = "CORRELATION"
    RELATIVE_STRENGTH = "RELATIVE_STRENGTH"
    VOLATILITY = "VOLATILITY"
    DIVERGENCE = "DIVERGENCE"
    REGIME = "REGIME"


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservationRecord:
    instrument: str
    source: str
    source_symbol: str
    source_timestamp: datetime
    receipt_timestamp: datetime
    first_available_timestamp: datetime
    timeframe: str
    price_basis: str
    value: Decimal | None
    unit: str
    currency: str | None = None
    bid: Decimal | None = None
    ask: Decimal | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    volume: Decimal | None = None
    market_status: MarketStatus = MarketStatus.UNKNOWN
    freshness_seconds: int | None = None
    quality: DataQuality = DataQuality.QUALIFIED
    quality_flags: tuple[str, ...] = ()
    collection_run_id: str = "OFFLINE"
    schema_version: str = OBSERVATION_SCHEMA

    def __post_init__(self) -> None:
        if self.schema_version != OBSERVATION_SCHEMA:
            raise ValueError("unsupported observation schema")
        for name in ("instrument", "source", "source_symbol", "timeframe", "price_basis", "unit", "collection_run_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"{name} must be nonempty trimmed text")
        source_time = utc(self.source_timestamp)
        receipt = utc(self.receipt_timestamp)
        available = utc(self.first_available_timestamp)
        if available > receipt:
            raise ValueError("first-available timestamp cannot follow receipt")
        if source_time > receipt:
            raise ValueError("source timestamp cannot follow receipt")
        object.__setattr__(self, "source_timestamp", source_time)
        object.__setattr__(self, "receipt_timestamp", receipt)
        object.__setattr__(self, "first_available_timestamp", available)
        if self.freshness_seconds is not None and self.freshness_seconds < 0:
            raise ValueError("freshness must be nonnegative")
        if not isinstance(self.market_status, MarketStatus) or not isinstance(self.quality, DataQuality):
            raise ValueError("invalid observation classification")
        if len(set(self.quality_flags)) != len(self.quality_flags):
            raise ValueError("duplicate quality flag")
        for name in ("value", "bid", "ask", "open", "high", "low", "close", "volume"):
            decimal_text(getattr(self, name))
        if self.bid is not None and self.ask is not None and self.bid > self.ask:
            raise ValueError("bid cannot exceed ask")
        if self.low is not None and self.high is not None and self.low > self.high:
            raise ValueError("low cannot exceed high")

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "instrument": self.instrument,
            "source": self.source,
            "source_symbol": self.source_symbol,
            "source_timestamp": iso(self.source_timestamp),
            "receipt_timestamp": iso(self.receipt_timestamp),
            "first_available_timestamp": iso(self.first_available_timestamp),
            "timeframe": self.timeframe,
            "price_basis": self.price_basis,
            "value": decimal_text(self.value),
            "unit": self.unit,
            "currency": self.currency,
            "bid": decimal_text(self.bid),
            "ask": decimal_text(self.ask),
            "open": decimal_text(self.open),
            "high": decimal_text(self.high),
            "low": decimal_text(self.low),
            "close": decimal_text(self.close),
            "volume": decimal_text(self.volume),
            "market_status": self.market_status.value,
            "freshness_seconds": self.freshness_seconds,
            "quality": self.quality.value,
            "quality_flags": sorted(self.quality_flags),
            "collection_run_id": self.collection_run_id,
        }

    @property
    def record_id(self) -> str:
        return fingerprint(OBSERVATION_SCHEMA, self.payload())


@dataclass(frozen=True, slots=True, kw_only=True)
class RelationshipRecord:
    kind: RelationshipKind
    left_instrument: str
    right_instrument: str | None
    as_of: datetime
    available_at: datetime
    window: str
    sample_count: int
    algorithm_version: str
    value: Decimal | None
    classification: str
    source_observation_ids: tuple[str, ...]
    quality: DataQuality
    details: dict[str, Any] = field(default_factory=dict)
    schema_version: str = RELATIONSHIP_SCHEMA

    def __post_init__(self) -> None:
        if self.schema_version != RELATIONSHIP_SCHEMA:
            raise ValueError("unsupported relationship schema")
        if self.sample_count < 0:
            raise ValueError("sample_count must be nonnegative")
        if not self.left_instrument or not self.window or not self.algorithm_version or not self.classification:
            raise ValueError("relationship identity fields are required")
        as_of = utc(self.as_of)
        available = utc(self.available_at)
        if available < as_of:
            raise ValueError("relationship cannot be available before its as-of time")
        object.__setattr__(self, "as_of", as_of)
        object.__setattr__(self, "available_at", available)
        decimal_text(self.value)

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "kind": self.kind.value,
            "left_instrument": self.left_instrument,
            "right_instrument": self.right_instrument,
            "as_of": iso(self.as_of),
            "available_at": iso(self.available_at),
            "window": self.window,
            "sample_count": self.sample_count,
            "algorithm_version": self.algorithm_version,
            "value": decimal_text(self.value),
            "classification": self.classification,
            "source_observation_ids": list(self.source_observation_ids),
            "quality": self.quality.value,
            "details": self.details,
        }

    @property
    def record_id(self) -> str:
        return fingerprint(RELATIONSHIP_SCHEMA, self.payload())


@dataclass(frozen=True, slots=True, kw_only=True)
class GraphNode:
    node_type: str
    natural_key: str
    label: str
    valid_from: datetime
    recorded_at: datetime
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def node_id(self) -> str:
        return fingerprint("RAGNATELA_GRAPH_NODE_V1", {
            "type": self.node_type, "key": self.natural_key,
        })


@dataclass(frozen=True, slots=True, kw_only=True)
class GraphEdge:
    edge_type: str
    from_node_id: str
    to_node_id: str
    valid_from: datetime
    recorded_at: datetime
    relationship_record_id: str | None
    attributes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "valid_from", utc(self.valid_from))
        object.__setattr__(self, "recorded_at", utc(self.recorded_at))
        if self.recorded_at < self.valid_from:
            raise ValueError("edge record time cannot precede valid time")

    @property
    def edge_id(self) -> str:
        return fingerprint("RAGNATELA_GRAPH_EDGE_V1", {
            "edge_type": self.edge_type,
            "from": self.from_node_id,
            "to": self.to_node_id,
            "valid_from": iso(self.valid_from),
            "recorded_at": iso(self.recorded_at),
            "relationship_record_id": self.relationship_record_id,
            "attributes": self.attributes,
        })


__all__ = [
    "DataQuality", "GraphEdge", "GraphNode", "MarketStatus", "ObservationRecord",
    "RelationshipKind", "RelationshipRecord", "decimal_text", "fingerprint", "iso", "utc",
]
