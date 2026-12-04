"""Immutable, observer-only R8 summary at the canonical MarketState boundary."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping

from ragnatela.canonical import canonical_json_bytes
from ragnatela.state import MarketState
from ragnatela.association import _instant
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, _DIGEST
from ragnatela.hypotheses import Channel, Horizon
from ragnatela.regimes import RegimeResult, RegimeState


FEATURE_KEY = "RAGNATELA_XAU"
SCHEMA_VERSION = "RAGNATELA_MARKET_STATE_V1"
_DURATIONS = {"M1": timedelta(minutes=1), "M5": timedelta(minutes=5),
              "M15": timedelta(minutes=15), "M30": timedelta(minutes=30),
              "H1": timedelta(hours=1), "H4": timedelta(hours=4)}
_TUPLE_FIELDS = ("r7_links", "conflicts", "r7_conflicts", "missing_channels",
                 "deferred_channels", "single_driver_channels", "stale_channels",
                 "prior_date_channels", "evidence_support")


@dataclass(frozen=True, slots=True)
class RagnatelaHandoff:
    schema_version: str
    as_of: str
    horizon: str
    result_id: str
    result_fingerprint: str
    state: str
    configuration: str
    coverage: tuple[int, int]
    r7_links: tuple[tuple[str, str, str, str], ...]
    conflicts: tuple[tuple[str, str, str], ...]
    r7_conflicts: tuple[tuple[str, str, str, str], ...]
    missing_channels: tuple[str, ...]
    deferred_channels: tuple[str, ...]
    single_driver_channels: tuple[str, ...]
    stale_channels: tuple[str, ...]
    prior_date_channels: tuple[str, ...]
    evidence_support: tuple[tuple[str, int], ...]
    persistence: int
    transition_fingerprint: str | None
    evidence_authority: str | None
    availability_precision: str | None

    def __post_init__(self) -> None:
        at = _instant(self.as_of)
        if (self.schema_version != SCHEMA_VERSION
                or at.isoformat(timespec="microseconds").replace("+00:00", "Z") != self.as_of
                or self.horizon not in (Horizon.DAILY.value, Horizon.INTRADAY.value)
                or self.state not in RegimeState._value2member_map_
                or self.configuration not in RegimeState._value2member_map_
                or not isinstance(self.result_id, str) or not self.result_id
                or not isinstance(self.result_fingerprint, str) or len(self.result_fingerprint) != 64
                or any(c not in "0123456789abcdef" for c in self.result_fingerprint)
                or type(self.coverage) is not tuple or len(self.coverage) != 2
                or any(type(n) is not int or n < 0 for n in self.coverage)
                or self.coverage[0] > self.coverage[1]
                or type(self.persistence) is not int or self.persistence < 0):
            raise ValueError("invalid Ragnatela handoff")
        for name in _TUPLE_FIELDS:
            if not isinstance(getattr(self, name), tuple):
                raise ValueError("Ragnatela handoff requires immutable tuples")
        for name in ("r7_links", "conflicts", "r7_conflicts", "evidence_support"):
            if any(not isinstance(row, tuple) for row in getattr(self, name)):
                raise ValueError("Ragnatela handoff requires immutable reference rows")
        channels = Channel._value2member_map_
        for name in ("missing_channels", "deferred_channels", "single_driver_channels",
                     "stale_channels", "prior_date_channels"):
            values = getattr(self, name)
            if (any(type(v) is not str or v not in channels for v in values)
                    or len(set(values)) != len(values)):
                raise ValueError("invalid Ragnatela channel references")
        for name, width in (("r7_links", 4), ("conflicts", 3), ("r7_conflicts", 4)):
            for row in getattr(self, name):
                if len(row) != width or any(type(v) is not str or not v for v in row):
                    raise ValueError("invalid Ragnatela reference row")
                if row[0] not in channels or (name == "conflicts" and row[1] not in channels):
                    raise ValueError("invalid Ragnatela channel reference")
                digests = row[2:] if name == "r7_links" else row[1:] if name == "r7_conflicts" else ()
                if any(not _DIGEST.fullmatch(v) for v in digests):
                    raise ValueError("invalid Ragnatela reference fingerprint")
        support_keys = {"eligible_channels", "active_channels", "contributing_channels",
                        "single_driver_channels", "insufficient_channels", "undefined_channels",
                        "conflicting_channels", "persistence_slots"}
        if (any(len(row) != 2 or type(row[0]) is not str or row[0] not in support_keys
                or type(row[1]) is not int or row[1] < 0 for row in self.evidence_support)
                or {row[0] for row in self.evidence_support} != support_keys
                or len(self.evidence_support) != len(support_keys)):
            raise ValueError("invalid Ragnatela evidence support")
        if self.transition_fingerprint is not None and (
                type(self.transition_fingerprint) is not str
                or not _DIGEST.fullmatch(self.transition_fingerprint)):
            raise ValueError("invalid Ragnatela transition fingerprint")
        if self.evidence_authority is not None:
            EvidenceAuthority(self.evidence_authority)
        if self.availability_precision is not None:
            AvailabilityPrecision(self.availability_precision)

    @property
    def fingerprint(self) -> str:
        return sha256(canonical_json_bytes({"domain": SCHEMA_VERSION,
                                            "payload": _primitive(self)})).hexdigest()


def from_regime(result: RegimeResult) -> RagnatelaHandoff:
    """Copy only R8 diagnostics and R7 references, without the R1-R8 graph."""
    if not isinstance(result, RegimeResult):
        raise ValueError("R8 RegimeResult required")
    transition = result.transition
    transition_fingerprint = None if transition is None else sha256(canonical_json_bytes(
        transition.payload())).hexdigest()
    return RagnatelaHandoff(
        SCHEMA_VERSION, result.as_of, result.specification.horizon.value,
        result.result_id, result.fingerprint, result.state.value, result.configuration.value,
        result.coverage,
        tuple((c.value, identifier, spec, digest) for c, identifier, spec, digest in result.r7_links),
        tuple((c.left_channel.value, c.right_channel.value, c.nature) for c in result.conflicts),
        tuple((c.value, r7, left, right) for c, r7, left, right in result.r7_conflicts),
        tuple(c.value for c in result.missing_channels),
        tuple(c.value for c in result.deferred_channels),
        tuple(c.value for c in result.single_driver_channels),
        tuple(c.value for c in result.stale_channels),
        tuple(c.value for c in result.prior_date_channels),
        tuple(sorted(result.evidence_support.items())), result.persistence,
        transition_fingerprint,
        None if result.evidence_authority is None else result.evidence_authority.value,
        None if result.availability_precision is None else result.availability_precision.value,
    )


def _cut(state: MarketState) -> datetime:
    candle = state.candle
    if (candle.instrument != "XAUUSD" or candle.complete is not True
            or candle.timeframe not in _DURATIONS or candle.timestamp.tzinfo is None
            or candle.timestamp.utcoffset() is None):
        raise ValueError("Ragnatela requires a complete supported XAUUSD candle")
    return candle.timestamp.astimezone(timezone.utc) + _DURATIONS[candle.timeframe]


def validate_attachment(state: MarketState, handoff: object) -> None:
    """Called by MarketState itself, including direct construction."""
    if not isinstance(handoff, RagnatelaHandoff):
        raise ValueError("reserved Ragnatela slot requires a RagnatelaHandoff")
    if _instant(handoff.as_of) > _cut(state):
        raise ValueError("Ragnatela context is future-known at candle availability")


def attach_regime(state: MarketState, *, result: RegimeResult) -> MarketState:
    if not isinstance(state, MarketState):
        raise ValueError("MarketState required")
    handoff = from_regime(result)
    validate_attachment(state, handoff)
    previous = state.features.get(FEATURE_KEY)
    if previous is not None:
        if not isinstance(previous, RagnatelaHandoff) or previous.fingerprint != handoff.fingerprint:
            raise ValueError("conflicting Ragnatela attachment")
        return state
    features = dict(state.features)
    features[FEATURE_KEY] = handoff
    return MarketState(state.candle, MappingProxyType(features))


def get_context(state: MarketState) -> RagnatelaHandoff | None:
    """Absence remains absent; insufficient R8 evidence remains explicit."""
    return state.features.get(FEATURE_KEY)


def _primitive(value: object) -> object:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("MarketState Decimal must be finite")
        if value == 0:
            return "0"
        # Remove trailing zeros by tuple construction, without context rounding.
        sign, digits, exponent = value.as_tuple()
        while digits[-1] == 0:
            digits, exponent = digits[:-1], exponent + 1
        return str(Decimal((sign, digits, exponent)))
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _primitive(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {key: _primitive(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_primitive(item) for item in value]
    return value


def context_bytes(handoff: RagnatelaHandoff) -> bytes:
    if not isinstance(handoff, RagnatelaHandoff):
        raise ValueError("RagnatelaHandoff required")
    return canonical_json_bytes(_primitive(handoff))


def context_from_bytes(raw: bytes) -> RagnatelaHandoff:
    if not isinstance(raw, bytes):
        raise ValueError("canonical Ragnatela bytes required")
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate context key")
            value[key] = item
        return value

    payload = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(payload, dict) or set(payload) != {f.name for f in fields(RagnatelaHandoff)}:
        raise ValueError("invalid Ragnatela context fields")
    for name in _TUPLE_FIELDS:
        payload[name] = tuple(tuple(row) if isinstance(row, list) else row for row in payload[name])
    payload["coverage"] = tuple(payload["coverage"])
    result = RagnatelaHandoff(**payload)
    if context_bytes(result) != raw:
        raise ValueError("noncanonical Ragnatela context bytes")
    return result


def market_state_bytes(state: MarketState) -> bytes:
    """Canonical C4 bytes; no-context states retain their existing shape."""
    return canonical_json_bytes(_primitive(state))


def market_state_fingerprint(state: MarketState) -> str:
    return sha256(market_state_bytes(state)).hexdigest()
