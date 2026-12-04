"""Deterministic, single-instrument measurements from R2 snapshots only."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum
from hashlib import sha256

from ragnatela.canonical import canonical_json_bytes
from ragnatela.contracts import (
    AvailabilityPrecision, CandleObservation, EvidenceAuthority, Frequency,
    ObservationStatus, Snapshot, _decimal, _time,
)
from ragnatela.alignment import _eligible


class FeatureKind(str, Enum):
    SIMPLE_RETURN = "SIMPLE_RETURN"
    LOG_RETURN = "LOG_RETURN"
    ABSOLUTE_CHANGE = "ABSOLUTE_CHANGE"
    BASIS_POINT_CHANGE = "BASIS_POINT_CHANGE"
    ROLLING_MEAN = "ROLLING_MEAN"
    ROLLING_STD = "ROLLING_STD"
    ROLLING_VOLATILITY = "ROLLING_VOLATILITY"
    Z_SCORE = "Z_SCORE"
    VOLATILITY_SCALED_MOVE = "VOLATILITY_SCALED_MOVE"


class FeatureStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    STALE = "STALE"
    WARMUP = "WARMUP"
    MISSING = "MISSING"
    REJECTED = "REJECTED"
    CONFLICT = "CONFLICT"
    UNSUPPORTED = "UNSUPPORTED"
    INVALID_DOMAIN = "INVALID_DOMAIN"
    UNDEFINED = "UNDEFINED"


_YIELDS = frozenset({"US02Y", "US10Y", "US10Y_REAL"})
_PRICES = frozenset({"XAUUSD", "XAGUSD", "USD_INDEX_PROXY_FED_BROAD"})
_PRECISION_RANK = {AvailabilityPrecision.EXACT_TIMESTAMP: 0,
                   AvailabilityPrecision.CANDLE_CLOSE: 1,
                   AvailabilityPrecision.DATE_LEVEL: 2,
                   AvailabilityPrecision.UNKNOWN: 3}
_EVIDENCE_RANK = {EvidenceAuthority.POINT_IN_TIME_CERTIFIED: 0,
                  EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION: 1,
                  EvidenceAuthority.UNKNOWN: 2}
_VERSION = "R4_V1"


def allowed_feature_kinds(instrument_id: str) -> frozenset[FeatureKind]:
    """Definition-only R3 linkage; no driver or target receives a score."""
    shared = frozenset({FeatureKind.ABSOLUTE_CHANGE, FeatureKind.ROLLING_MEAN,
                        FeatureKind.ROLLING_STD, FeatureKind.Z_SCORE})
    if instrument_id in _YIELDS:
        return shared | {FeatureKind.BASIS_POINT_CHANGE}
    if instrument_id in _PRICES:
        return shared | {FeatureKind.SIMPLE_RETURN, FeatureKind.LOG_RETURN,
                         FeatureKind.ROLLING_VOLATILITY, FeatureKind.VOLATILITY_SCALED_MOVE}
    return frozenset()


@dataclass(frozen=True, slots=True)
class Feature:
    kind: FeatureKind
    version: str
    instrument_id: str
    frequency: Frequency | None
    as_of: str
    window: int | None
    unit: str
    status: FeatureStatus
    value: Decimal | None
    reason_codes: tuple[str, ...]
    evaluation_snapshot_fingerprint: str
    source_observation_fingerprints: tuple[str, ...]
    source_snapshot_fingerprints: tuple[str, ...]
    source_event_times: tuple[str, ...]
    availability_precision: AvailabilityPrecision | None
    evidence_authority: EvidenceAuthority | None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, FeatureKind) or not isinstance(self.status, FeatureStatus):
            raise ValueError("invalid feature kind or status")
        if self.version != _VERSION:
            raise ValueError("unrecognized formula version")
        present = self.status in {FeatureStatus.AVAILABLE, FeatureStatus.STALE}
        if present != (self.value is not None):
            raise ValueError("feature value and status disagree")
        if self.value is not None and (not isinstance(self.value, Decimal) or not self.value.is_finite()):
            raise ValueError("feature value must be finite Decimal")
        if len(self.source_observation_fingerprints) != len(self.source_snapshot_fingerprints) or len(self.source_event_times) != len(self.source_observation_fingerprints):
            raise ValueError("source lineage lengths disagree")

    @property
    def fingerprint(self) -> str:
        payload = {
            "kind": self.kind.value, "version": self.version,
            "instrument_id": self.instrument_id,
            "frequency": None if self.frequency is None else self.frequency.value,
            "as_of": self.as_of, "window": self.window, "unit": self.unit,
            "status": self.status.value,
            "value": None if self.value is None else _decimal(self.value),
            "reason_codes": list(self.reason_codes),
            "evaluation_snapshot_fingerprint": self.evaluation_snapshot_fingerprint,
            "source_observation_fingerprints": list(self.source_observation_fingerprints),
            "source_snapshot_fingerprints": list(self.source_snapshot_fingerprints),
            "source_event_times": list(self.source_event_times),
            "availability_precision": None if self.availability_precision is None else self.availability_precision.value,
            "evidence_authority": None if self.evidence_authority is None else self.evidence_authority.value,
        }
        return sha256(canonical_json_bytes({"domain": "RAGNATELA_FEATURE_V1", "payload": payload})).hexdigest()


def calculate_feature(*, snapshots: tuple[Snapshot, ...], instrument_id: str,
                      kind: FeatureKind, window: int | None = None) -> Feature:
    """Measure one series at the last R2 snapshot's UTC as-of.

    Windows count distinct selected observations. Repeated stale selections
    do not create fictitious observations. No provider or storage is read.
    """
    if not isinstance(snapshots, tuple) or not snapshots or any(not isinstance(s, Snapshot) for s in snapshots):
        raise ValueError("nonempty R2 snapshot tuple required")
    if not isinstance(kind, FeatureKind):
        raise ValueError("unsupported feature kind")
    if not isinstance(instrument_id, str) or not instrument_id:
        raise ValueError("instrument_id required")
    if kind in {FeatureKind.ROLLING_MEAN, FeatureKind.ROLLING_STD,
                FeatureKind.ROLLING_VOLATILITY, FeatureKind.Z_SCORE,
                FeatureKind.VOLATILITY_SCALED_MOVE}:
        if type(window) is not int or window < 2:
            raise ValueError("rolling window must be at least two observations")
    elif window is not None:
        raise ValueError("nonrolling feature cannot have a window")
    if any(left.as_of >= right.as_of for left, right in zip(snapshots, snapshots[1:])):
        raise ValueError("snapshots must have strictly increasing as-of times")
    if any(s.policy != snapshots[-1].policy for s in snapshots):
        raise ValueError("snapshot policies must match")
    items = []
    for snapshot in snapshots:
        matches = [item for item in snapshot.items if item.instrument.canonical_id == instrument_id]
        if len(matches) != 1:
            raise ValueError("instrument must occur in every snapshot")
        items.append(matches[0])
    instrument = items[-1].instrument
    if any(item.instrument != instrument for item in items):
        raise ValueError("instrument identity changed")
    for snapshot, item in zip(snapshots, items):
        if item.observation is not None:
            allowed, reason, status = _eligible(item.observation, snapshot.as_of, snapshot.policy)
            if not allowed or status is not item.status or (reason and reason not in item.reason_codes):
                raise ValueError("snapshot selection violates R2 eligibility")
    frequency = next((item.observation.frequency for item in reversed(items)
                      if item.observation is not None), None)
    if any(item.observation is not None and item.observation.frequency is not frequency for item in items):
        raise ValueError("mixed frequencies")
    supported = (kind in allowed_feature_kinds(instrument_id) and
                 ((instrument_id in _YIELDS and instrument.unit == "PERCENT_PER_ANNUM") or
                  (instrument_id in {"XAUUSD", "XAGUSD"} and instrument.unit == "USD_PER_TROY_OUNCE") or
                  (instrument_id == "USD_INDEX_PROXY_FED_BROAD" and instrument.unit == "INDEX_JAN_2006_100")))
    unit = ("BASIS_POINTS" if kind is FeatureKind.BASIS_POINT_CHANGE else
            instrument.unit if kind in {FeatureKind.ABSOLUTE_CHANGE, FeatureKind.ROLLING_MEAN,
                                        FeatureKind.ROLLING_STD} else
            "RATIO" if kind in {FeatureKind.SIMPLE_RETURN, FeatureKind.VOLATILITY_SCALED_MOVE} else
            "LOG_RATIO" if kind is FeatureKind.LOG_RETURN else
            "RETURN_STD" if kind is FeatureKind.ROLLING_VOLATILITY else "Z_SCORE")
    current = items[-1]
    rows = []
    seen = set()
    for snapshot, item in zip(reversed(snapshots), reversed(items)):
        observation = item.observation
        if observation is None:
            continue
        if observation.event_time in seen:
            continue
        seen.add(observation.event_time)
        rows.append((observation, item, snapshot))
    rows.reverse()
    required = (window + 1 if kind in {FeatureKind.ROLLING_VOLATILITY,
                                       FeatureKind.VOLATILITY_SCALED_MOVE} else
                window if window is not None else 2)
    sources = rows[-required:]
    def result(status: FeatureStatus, value: Decimal | None = None,
               reasons: tuple[str, ...] = ()) -> Feature:
        observations = [row[0] for row in sources]
        precisions = [o.availability_authority.precision for o in observations]
        evidences = [o.evidence_authority for o in observations]
        return Feature(kind, _VERSION, instrument_id, frequency, _time(snapshots[-1].as_of),
                       window, unit, status, value, tuple(sorted(set(reasons))),
                       snapshots[-1].fingerprint,
                       tuple(o.fingerprint for o in observations),
                       tuple(row[2].fingerprint for row in sources),
                       tuple(_time(o.event_time) if hasattr(o.event_time, "hour")
                             else o.event_time.isoformat() for o in observations),
                       max(precisions, key=_PRECISION_RANK.get) if precisions else None,
                       max(evidences, key=_EVIDENCE_RANK.get) if evidences else None)
    if not supported:
        return result(FeatureStatus.UNSUPPORTED, reasons=("UNSUPPORTED_FEATURE_INSTRUMENT",))
    if current.status not in {ObservationStatus.FRESH, ObservationStatus.STALE}:
        return result(FeatureStatus[current.status.value], reasons=current.reason_codes)
    if len(rows) < required:
        return result(FeatureStatus.WARMUP, reasons=("INSUFFICIENT_OBSERVATIONS",))
    values = [o.close if isinstance(o, CandleObservation) else o.value for o, _, _ in sources]
    if instrument_id in _PRICES and any(v <= 0 for v in values):
        return result(FeatureStatus.INVALID_DOMAIN, reasons=("NONPOSITIVE_PRICE_OR_INDEX",))
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        if kind is FeatureKind.SIMPLE_RETURN:
            value = values[-1] / values[-2] - 1
        elif kind is FeatureKind.LOG_RETURN:
            value = (values[-1] / values[-2]).ln()
        elif kind is FeatureKind.ABSOLUTE_CHANGE:
            value = values[-1] - values[-2]
        elif kind is FeatureKind.BASIS_POINT_CHANGE:
            value = (values[-1] - values[-2]) * 100  # stored percentage points
        elif kind is FeatureKind.ROLLING_MEAN:
            value = sum(values) / len(values)
        elif kind in {FeatureKind.ROLLING_STD, FeatureKind.Z_SCORE}:
            mean = sum(values) / len(values)
            variance = sum((v - mean) ** 2 for v in values) / len(values)
            std = variance.sqrt()
            if kind is FeatureKind.Z_SCORE and std == 0:
                return result(FeatureStatus.UNDEFINED, reasons=("ZERO_VARIANCE",))
            value = std if kind is FeatureKind.ROLLING_STD else (values[-1] - mean) / std
        else:
            returns = [new / old - 1 for old, new in zip(values, values[1:])]
            mean = sum(returns) / len(returns)
            std = (sum((r - mean) ** 2 for r in returns) / len(returns)).sqrt()
            if kind is FeatureKind.VOLATILITY_SCALED_MOVE and std == 0:
                return result(FeatureStatus.UNDEFINED, reasons=("ZERO_VARIANCE",))
            value = std if kind is FeatureKind.ROLLING_VOLATILITY else returns[-1] / std
        value = +value
    status = (FeatureStatus.STALE if any(item.status is ObservationStatus.STALE for _, item, _ in sources)
              else FeatureStatus.AVAILABLE)
    return result(status, value, tuple(sorted({reason for _, item, _ in sources
                                               for reason in item.reason_codes})))
