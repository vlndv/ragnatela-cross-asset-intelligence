"""Provider-neutral, observer-only cross-asset research contracts.

No object here acquires data or decides trades. A supplied ``available_at``
cannot precede local capture; verified earlier availability needs a later,
separately authorized authority contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
import re
from typing import TypeAlias

from ragnatela.canonical import canonical_json_bytes


_IDENTIFIER = re.compile(r"^[A-Z][A-Z0-9_]*$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


def _id(value: str, name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be an uppercase identifier")
    return value


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} must be nonempty trimmed text")
    return value


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc)


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _number(value: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    return value


def _decimal(value: Decimal) -> str:
    # Formatting is exact; normalize() would round under the caller's context.
    if value == 0:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _fingerprint(domain: str, payload: dict) -> str:
    return sha256(canonical_json_bytes({"domain": domain, "payload": payload})).hexdigest()


def _reasons(values: tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(values, tuple) or any(not isinstance(v, str) or not _IDENTIFIER.fullmatch(v) for v in values):
        raise ValueError("reason codes must be uppercase identifiers")
    if len(set(values)) != len(values):
        raise ValueError("duplicate reason code")
    return tuple(sorted(values))


def _session_age(then: date, now: date, closed: tuple[date, ...]) -> int:
    """Count UTC weekday sessions after a date, excluding declared closures."""
    age = 0
    day = then
    closures = frozenset(closed)
    while day < now:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in closures:
            age += 1
    return age


class InstrumentKind(str, Enum):
    OBSERVED = "OBSERVED"
    DERIVED = "DERIVED"


class Frequency(str, Enum):
    TICK = "TICK"
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"
    MO1 = "MO1"
    Q1 = "Q1"
    EVENT = "EVENT"


class ObservationStatus(str, Enum):
    FRESH = "FRESH"
    STALE = "STALE"
    MISSING = "MISSING"
    REJECTED = "REJECTED"
    UNSUPPORTED = "UNSUPPORTED"
    CONFLICT = "CONFLICT"


class AvailabilityPrecision(str, Enum):
    EXACT_TIMESTAMP = "EXACT_TIMESTAMP"
    CANDLE_CLOSE = "CANDLE_CLOSE"
    DATE_LEVEL = "DATE_LEVEL"
    UNKNOWN = "UNKNOWN"


class EvidenceAuthority(str, Enum):
    POINT_IN_TIME_CERTIFIED = "POINT_IN_TIME_CERTIFIED"
    HISTORICAL_PROVIDER_REPRESENTATION = "HISTORICAL_PROVIDER_REPRESENTATION"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class AvailabilityAuthority:
    """Precision of source-supported availability; a date never implies a time."""

    precision: AvailabilityPrecision
    date: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.precision, AvailabilityPrecision):
            raise ValueError("invalid availability precision")
        if self.precision is AvailabilityPrecision.DATE_LEVEL:
            if type(self.date) is not date:
                raise ValueError("date-level authority requires a calendar date")
        elif self.date is not None:
            raise ValueError("only date-level authority may carry a calendar date")

    def _payload(self) -> dict:
        return {"precision": self.precision.value,
                "date": None if self.date is None else self.date.isoformat()}


class EvidenceCategory(str, Enum):
    NORMALIZED_MOVEMENT = "NORMALIZED_MOVEMENT"
    CORRELATION = "CORRELATION"
    DIVERGENCE = "DIVERGENCE"
    RELATIVE_STRENGTH = "RELATIVE_STRENGTH"
    TRANSMISSION = "TRANSMISSION"
    REGIME = "REGIME"


class ContextQuality(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    EMPTY = "EMPTY"


@dataclass(frozen=True, slots=True)
class Instrument:
    canonical_id: str
    asset_class: str
    market: str
    unit: str
    kind: InstrumentKind
    base: str | None = None
    quote: str | None = None

    def __post_init__(self) -> None:
        for name in ("canonical_id", "asset_class", "market", "unit"):
            _id(getattr(self, name), name)
        if not isinstance(self.kind, InstrumentKind):
            raise ValueError("invalid instrument kind")
        if (self.base is None) != (self.quote is None):
            raise ValueError("base and quote must be supplied together")
        if self.base is not None:
            _id(self.base, "base")
            _id(self.quote, "quote")

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_INSTRUMENT", {
            "canonical_id": self.canonical_id, "asset_class": self.asset_class,
            "market": self.market, "unit": self.unit, "kind": self.kind.value,
            "base": self.base, "quote": self.quote,
        })


@dataclass(frozen=True, slots=True)
class Provenance:
    provider: str
    provider_symbol: str
    source_ref: str
    raw_sha256: str
    captured_at: datetime

    def __post_init__(self) -> None:
        _id(self.provider, "provider")
        _text(self.provider_symbol, "provider_symbol")
        _text(self.source_ref, "source_ref")
        if not isinstance(self.raw_sha256, str) or not _DIGEST.fullmatch(self.raw_sha256):
            raise ValueError("raw_sha256 must be lowercase SHA-256")
        object.__setattr__(self, "captured_at", _utc(self.captured_at))

    def _payload(self) -> dict:
        return {"provider": self.provider, "provider_symbol": self.provider_symbol,
                "source_ref": self.source_ref, "raw_sha256": self.raw_sha256,
                "captured_at": _time(self.captured_at)}


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation:
    instrument: Instrument
    event_time: datetime | date
    available_at: datetime | None
    frequency: Frequency
    unit: str
    provenance: Provenance
    version: str
    availability_authority: AvailabilityAuthority | None = None
    evidence_authority: EvidenceAuthority | None = None

    def __post_init__(self) -> None:
        if type(self) is Observation:
            raise TypeError("use ScalarObservation or CandleObservation")
        if not isinstance(self.instrument, Instrument) or not isinstance(self.provenance, Provenance):
            raise ValueError("instrument and provenance are required")
        authority = self.availability_authority
        if authority is not None and not isinstance(authority, AvailabilityAuthority):
            raise ValueError("invalid availability authority")
        if self.evidence_authority is not None and not isinstance(self.evidence_authority, EvidenceAuthority):
            raise ValueError("invalid evidence authority")
        if authority is not None and authority.precision is AvailabilityPrecision.DATE_LEVEL:
            if type(self.event_time) is not date or self.available_at is not None:
                raise ValueError("date-level observations require dates without an intraday availability")
            if authority.date < self.event_time:
                raise ValueError("availability date cannot precede observation date")
        elif authority is not None and authority.precision is AvailabilityPrecision.UNKNOWN:
            if self.available_at is not None:
                raise ValueError("unknown authority cannot claim an availability timestamp")
            if isinstance(self.event_time, datetime):
                object.__setattr__(self, "event_time", _utc(self.event_time))
            elif type(self.event_time) is not date:
                raise ValueError("event must be an aware timestamp or calendar date")
        else:
            object.__setattr__(self, "event_time", _utc(self.event_time))
            object.__setattr__(self, "available_at", _utc(self.available_at))
            historical_close = (authority is not None
                                and authority.precision is AvailabilityPrecision.CANDLE_CLOSE
                                and self.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
                                and self.available_at == self.event_time)
            if (self.available_at < self.event_time or
                    (self.available_at < self.provenance.captured_at and not historical_close)):
                raise ValueError("availability cannot precede event or capture")
            if authority is not None and authority.precision is AvailabilityPrecision.CANDLE_CLOSE:
                if not isinstance(self, CandleObservation) or self.available_at != self.event_time:
                    raise ValueError("candle-close authority requires availability at candle close")
        if not isinstance(self.frequency, Frequency):
            raise ValueError("unsupported frequency")
        if self.unit != self.instrument.unit:
            raise ValueError("observation unit differs from instrument unit")
        _id(self.version, "version")

    def _payload(self) -> dict:
        event = (_time(self.event_time) if isinstance(self.event_time, datetime)
                 else self.event_time.isoformat())
        payload = {"instrument": self.instrument.fingerprint,
                   "event_time": event,
                   "available_at": None if self.available_at is None else _time(self.available_at),
                   "frequency": self.frequency.value, "unit": self.unit,
                   "provenance": self.provenance._payload(), "version": self.version}
        if self.availability_authority is not None:
            payload["availability_authority"] = self.availability_authority._payload()
        if self.evidence_authority is not None:
            payload["evidence_authority"] = self.evidence_authority.value
        return payload


@dataclass(frozen=True, slots=True, kw_only=True)
class ScalarObservation(Observation):
    value: Decimal

    def __post_init__(self) -> None:
        super(ScalarObservation, self).__post_init__()
        _number(self.value, "value")

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_SCALAR_OBSERVATION", {
            **self._payload(), "value": _decimal(self.value),
        })


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleObservation(Observation):
    start_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None

    def __post_init__(self) -> None:
        super(CandleObservation, self).__post_init__()
        if not isinstance(self.event_time, datetime):
            raise ValueError("candle event_time must be an aware timestamp")
        if self.frequency in {Frequency.TICK, Frequency.MO1, Frequency.Q1, Frequency.EVENT}:
            raise ValueError("unsupported candle timeframe")
        object.__setattr__(self, "start_time", _utc(self.start_time))
        if self.start_time >= self.event_time:
            raise ValueError("candle event_time must be its later close time")
        for name in ("open", "high", "low", "close"):
            _number(getattr(self, name), name)
        if self.high < self.low or not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("invalid candle OHLC geometry")
        if self.volume is not None and _number(self.volume, "volume") < 0:
            raise ValueError("volume must be nonnegative")

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_CANDLE_OBSERVATION", {
            **self._payload(), "start_time": _time(self.start_time),
            "open": _decimal(self.open), "high": _decimal(self.high),
            "low": _decimal(self.low), "close": _decimal(self.close),
            "volume": None if self.volume is None else _decimal(self.volume),
        })


MarketObservation: TypeAlias = ScalarObservation | CandleObservation


@dataclass(frozen=True, slots=True)
class TimedAgeRule:
    instrument_id: str
    frequency: Frequency
    fresh_for: timedelta
    max_age: timedelta

    def __post_init__(self) -> None:
        _id(self.instrument_id, "instrument_id")
        if not isinstance(self.frequency, Frequency) or not isinstance(self.fresh_for, timedelta) or not isinstance(self.max_age, timedelta):
            raise ValueError("invalid candle age rule")
        if self.fresh_for < timedelta(0) or self.max_age < self.fresh_for:
            raise ValueError("invalid candle age bounds")

    def _payload(self) -> dict:
        return {"instrument_id": self.instrument_id, "frequency": self.frequency.value,
                "fresh_for_us": self.fresh_for // timedelta(microseconds=1),
                "max_age_us": self.max_age // timedelta(microseconds=1)}


@dataclass(frozen=True, slots=True)
class PriorDateRule:
    instrument_id: str
    max_prior_sessions: int
    closed_dates: tuple[date, ...] = ()

    def __post_init__(self) -> None:
        _id(self.instrument_id, "instrument_id")
        if type(self.max_prior_sessions) is not int or self.max_prior_sessions < 0:
            raise ValueError("invalid prior session limit")
        if not isinstance(self.closed_dates, tuple) or any(type(day) is not date for day in self.closed_dates):
            raise ValueError("closed dates must be calendar dates")
        if len(set(self.closed_dates)) != len(self.closed_dates):
            raise ValueError("duplicate closed date")
        object.__setattr__(self, "closed_dates", tuple(sorted(self.closed_dates)))

    def _payload(self) -> dict:
        return {"instrument_id": self.instrument_id, "max_prior_sessions": self.max_prior_sessions,
                "closed_dates": [day.isoformat() for day in self.closed_dates]}


@dataclass(frozen=True, slots=True)
class SnapshotPolicy:
    allow_historical_representation: bool = False
    timed_age_rules: tuple[TimedAgeRule, ...] = ()
    prior_date_rules: tuple[PriorDateRule, ...] = ()

    def __post_init__(self) -> None:
        if type(self.allow_historical_representation) is not bool:
            raise ValueError("invalid evidence policy")
        if (not isinstance(self.timed_age_rules, tuple) or
                any(not isinstance(rule, TimedAgeRule) for rule in self.timed_age_rules) or
                not isinstance(self.prior_date_rules, tuple) or
                any(not isinstance(rule, PriorDateRule) for rule in self.prior_date_rules)):
            raise ValueError("invalid age policy")
        candle_keys = [(rule.instrument_id, rule.frequency.value) for rule in self.timed_age_rules]
        date_keys = [rule.instrument_id for rule in self.prior_date_rules]
        if len(set(candle_keys)) != len(candle_keys) or len(set(date_keys)) != len(date_keys):
            raise ValueError("duplicate age rule")
        object.__setattr__(self, "timed_age_rules", tuple(sorted(
            self.timed_age_rules, key=lambda rule: (rule.instrument_id, rule.frequency.value))))
        object.__setattr__(self, "prior_date_rules", tuple(sorted(
            self.prior_date_rules, key=lambda rule: rule.instrument_id)))

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_SNAPSHOT_POLICY", {
            "allow_historical_representation": self.allow_historical_representation,
            "timed_age_rules": [rule._payload() for rule in self.timed_age_rules],
            "prior_date_rules": [rule._payload() for rule in self.prior_date_rules],
        })


@dataclass(frozen=True, slots=True)
class SnapshotItem:
    instrument: Instrument
    status: ObservationStatus
    observation: MarketObservation | None = None
    reason_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.instrument, Instrument) or not isinstance(self.status, ObservationStatus):
            raise ValueError("invalid snapshot item")
        object.__setattr__(self, "reason_codes", _reasons(self.reason_codes))
        present = self.status in {ObservationStatus.FRESH, ObservationStatus.STALE}
        if present != (self.observation is not None):
            raise ValueError("status and observation presence disagree")
        if present and (not isinstance(self.observation, (ScalarObservation, CandleObservation))
                        or self.observation.instrument != self.instrument):
            raise ValueError("snapshot observation instrument mismatch")
        if (self.status == ObservationStatus.FRESH and self.reason_codes) or (self.status != ObservationStatus.FRESH and not self.reason_codes):
            raise ValueError("status requires matching reason codes")

    def _payload(self) -> dict:
        return {"instrument": self.instrument.fingerprint, "status": self.status.value,
                "observation": None if self.observation is None else self.observation.fingerprint,
                "reason_codes": list(self.reason_codes)}


@dataclass(frozen=True, slots=True)
class Snapshot:
    as_of: datetime
    items: tuple[SnapshotItem, ...]
    policy: SnapshotPolicy = field(default_factory=SnapshotPolicy)

    def __post_init__(self) -> None:
        object.__setattr__(self, "as_of", _utc(self.as_of))
        if not isinstance(self.policy, SnapshotPolicy):
            raise ValueError("invalid snapshot policy")
        if not isinstance(self.items, tuple) or any(not isinstance(item, SnapshotItem) for item in self.items):
            raise ValueError("snapshot items must be a tuple of SnapshotItem")
        ids = [item.instrument.canonical_id for item in self.items]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate canonical instrument in snapshot")
        for item in self.items:
            observation = item.observation
            if observation is None:
                continue
            authority = observation.availability_authority
            if authority is not None and authority.precision is AvailabilityPrecision.DATE_LEVEL:
                rule = next((rule for rule in self.policy.prior_date_rules
                             if rule.instrument_id == item.instrument.canonical_id), None)
                if (authority.date >= self.as_of.date() or rule is None or
                        _session_age(authority.date, self.as_of.date(), rule.closed_dates) > rule.max_prior_sessions):
                    raise ValueError("future or unqualified date-level observation in snapshot")
                if item.status is not ObservationStatus.STALE or "PRIOR_DATE" not in item.reason_codes:
                    raise ValueError("prior date-level observation must retain stale status")
            elif observation.available_at is None or observation.available_at > self.as_of:
                raise ValueError("future or unqualified observation in snapshot")
            if observation.evidence_authority is EvidenceAuthority.UNKNOWN or (
                    observation.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
                    and not self.policy.allow_historical_representation):
                raise ValueError("uncertified historical evidence in strict snapshot")
            if (observation.evidence_authority is EvidenceAuthority.POINT_IN_TIME_CERTIFIED
                    and observation.provenance.captured_at > self.as_of):
                raise ValueError("future capture in snapshot")
        object.__setattr__(self, "items", tuple(sorted(self.items, key=lambda item: item.instrument.canonical_id)))

    @property
    def fingerprint(self) -> str:
        payload = {"as_of": _time(self.as_of), "items": [item._payload() for item in self.items]}
        if self.policy != SnapshotPolicy():
            payload["policy"] = self.policy.fingerprint
        return _fingerprint("RAGNATELA_SNAPSHOT", payload)

    @property
    def completeness(self) -> dict[str, int]:
        counts = {"requested": len(self.items), "available": 0, "prior_stale": 0,
                  "missing": 0, "authority_excluded": 0, "inactive": 0, "conflict": 0}
        for item in self.items:
            if item.status in {ObservationStatus.FRESH, ObservationStatus.STALE}:
                counts["available"] += 1
                if item.status is ObservationStatus.STALE:
                    counts["prior_stale"] += 1
            elif item.status is ObservationStatus.REJECTED:
                counts["authority_excluded"] += 1
            elif item.status is ObservationStatus.UNSUPPORTED:
                counts["inactive"] += 1
            elif item.status is ObservationStatus.CONFLICT:
                counts["conflict"] += 1
            else:
                counts["missing"] += 1
        return counts


@dataclass(frozen=True, slots=True)
class Evidence:
    category: EvidenceCategory
    metric_id: str
    instrument_ids: tuple[str, ...]
    as_of: datetime
    source_snapshot_fingerprint: str
    status: ObservationStatus
    unit: str
    value: Decimal | str | None
    source_observation_fingerprints: tuple[str, ...] = ()
    reason_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.category, EvidenceCategory) or not isinstance(self.status, ObservationStatus):
            raise ValueError("invalid evidence category or status")
        _id(self.metric_id, "metric_id")
        _id(self.unit, "unit")
        object.__setattr__(self, "as_of", _utc(self.as_of))
        if not isinstance(self.instrument_ids, tuple) or not self.instrument_ids:
            raise ValueError("evidence requires instrument IDs")
        for item in self.instrument_ids:
            _id(item, "instrument ID")
        if len(set(self.instrument_ids)) != len(self.instrument_ids):
            raise ValueError("duplicate evidence instrument")
        object.__setattr__(self, "instrument_ids", tuple(sorted(self.instrument_ids)))
        for digest in (self.source_snapshot_fingerprint, *self.source_observation_fingerprints):
            if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
                raise ValueError("invalid evidence fingerprint reference")
        if len(set(self.source_observation_fingerprints)) != len(self.source_observation_fingerprints):
            raise ValueError("duplicate source observation fingerprint")
        object.__setattr__(self, "source_observation_fingerprints", tuple(sorted(self.source_observation_fingerprints)))
        object.__setattr__(self, "reason_codes", _reasons(self.reason_codes))
        present = self.status in {ObservationStatus.FRESH, ObservationStatus.STALE}
        if present != (self.value is not None):
            raise ValueError("evidence status and value presence disagree")
        if present:
            if isinstance(self.value, Decimal):
                _number(self.value, "value")
            else:
                _text(self.value, "value")
        if (self.status == ObservationStatus.FRESH and self.reason_codes) or (self.status != ObservationStatus.FRESH and not self.reason_codes):
            raise ValueError("evidence status requires matching reason codes")

    @property
    def fingerprint(self) -> str:
        value = _decimal(self.value) if isinstance(self.value, Decimal) else self.value
        return _fingerprint("RAGNATELA_EVIDENCE", {
            "category": self.category.value, "metric_id": self.metric_id,
            "instrument_ids": list(self.instrument_ids), "as_of": _time(self.as_of),
            "source_snapshot_fingerprint": self.source_snapshot_fingerprint,
            "status": self.status.value, "unit": self.unit, "value": value,
            "source_observation_fingerprints": list(self.source_observation_fingerprints),
            "reason_codes": list(self.reason_codes),
        })


@dataclass(frozen=True, slots=True)
class Context:
    as_of: datetime
    source_snapshot_fingerprint: str
    evidence: tuple[Evidence, ...] = field(default_factory=tuple)
    quality: ContextQuality = ContextQuality.EMPTY

    def __post_init__(self) -> None:
        object.__setattr__(self, "as_of", _utc(self.as_of))
        if not isinstance(self.source_snapshot_fingerprint, str) or not _DIGEST.fullmatch(self.source_snapshot_fingerprint):
            raise ValueError("invalid source snapshot fingerprint")
        if not isinstance(self.evidence, tuple) or any(not isinstance(item, Evidence) for item in self.evidence):
            raise ValueError("context evidence must be a tuple")
        if not isinstance(self.quality, ContextQuality):
            raise ValueError("invalid context quality")
        if any(item.as_of > self.as_of or item.source_snapshot_fingerprint != self.source_snapshot_fingerprint for item in self.evidence):
            raise ValueError("context evidence exceeds as_of or references another snapshot")
        keys = [(item.category.value, item.metric_id, item.instrument_ids) for item in self.evidence]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate context evidence")
        expected = (ContextQuality.EMPTY if not self.evidence else
                    ContextQuality.AVAILABLE if all(item.status == ObservationStatus.FRESH for item in self.evidence)
                    else ContextQuality.PARTIAL)
        if self.quality != expected:
            raise ValueError("context quality disagrees with included evidence")
        object.__setattr__(self, "evidence", tuple(sorted(self.evidence, key=lambda item: (item.category.value, item.metric_id, item.instrument_ids))))

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_CONTEXT", {
            "as_of": _time(self.as_of), "source_snapshot_fingerprint": self.source_snapshot_fingerprint,
            "evidence": [item.fingerprint for item in self.evidence], "quality": self.quality.value,
        })
