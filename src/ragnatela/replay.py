"""Deterministic, offline reconstruction of the existing R1--R9 observer chain."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256

from ragnatela.canonical import canonical_json_bytes
from ragnatela.state import MarketState
from ragnatela.alignment import build_snapshot
from ragnatela.association import AssociationSpec, analyze_association
from ragnatela.contracts import (
    AvailabilityPrecision, CandleObservation, EvidenceAuthority, Instrument,
    Frequency, MarketObservation, ScalarObservation, SnapshotPolicy, _time, _utc,
)
from ragnatela.driver_registry import REGISTRY
from ragnatela.features import FeatureKind, calculate_feature
from ragnatela.hypotheses import Horizon
from ragnatela.market_state import (
    _cut, attach_regime, from_regime, market_state_fingerprint,
)
from ragnatela.regimes import RegimeResult, RegimeSpec, describe_regime
from ragnatela.relationship import analyze_relationship
from ragnatela.transmission import aggregate_channel


_VERSION = "RAGNATELA_REPLAY_V1"
_MISSING = "PROPAGATE_R2_TO_R8_UNDEFINED_V1"
def _digest(domain: str, payload: dict) -> str:
    return sha256(canonical_json_bytes({"domain": domain, "payload": payload})).hexdigest()


@dataclass(frozen=True, slots=True)
class ReplaySpec:
    replay_id: str
    as_of: datetime
    horizon: Horizon
    slots: tuple[datetime, ...]
    instruments: tuple[Instrument, ...]
    evidence_fingerprints: tuple[str, ...]
    base_market_state_fingerprint: str
    policy: SnapshotPolicy
    regime_spec: RegimeSpec
    missing_behavior: str = _MISSING
    version: str = _VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.replay_id, str) or not self.replay_id or self.version != _VERSION:
            raise ValueError("invalid replay identity or version")
        if not isinstance(self.as_of, datetime) or self.as_of.utcoffset() != timedelta(0):
            raise ValueError("replay as_of must be aware UTC")
        at = _utc(self.as_of)
        object.__setattr__(self, "as_of", at)
        if (not isinstance(self.horizon, Horizon) or self.regime_spec != RegimeSpec.for_horizon(self.horizon)
                or not isinstance(self.policy, SnapshotPolicy) or self.missing_behavior != _MISSING):
            raise ValueError("replay requires exact R2/R8 specifications")
        if not isinstance(self.slots, tuple) or not self.slots:
            raise ValueError("explicit replay slots required")
        if any(not isinstance(slot, datetime) or slot.utcoffset() != timedelta(0)
               for slot in self.slots):
            raise ValueError("replay slots must be aware UTC")
        slots = tuple(_utc(slot) for slot in self.slots)
        if slots[-1] != at or any(a >= b for a, b in zip(slots, slots[1:])):
            raise ValueError("replay slots must increase strictly through as_of")
        object.__setattr__(self, "slots", slots)
        if (not isinstance(self.instruments, tuple) or not all(isinstance(i, Instrument) for i in self.instruments)
                or len({i.canonical_id for i in self.instruments}) != len(self.instruments)):
            raise ValueError("unique canonical instruments required")
        ids = {i.canonical_id for i in self.instruments}
        required = {"XAUUSD"} | {relationship.hypothesis.driver_id
                                 for channel in self.regime_spec.channels
                                 for relationship in channel.relationships}
        if ids != required:
            raise ValueError("instrument set differs from exact R3/R8 driver layer")
        units = {"XAUUSD": "USD_PER_TROY_OUNCE", "XAGUSD": "USD_PER_TROY_OUNCE",
                 "USD_INDEX_PROXY_FED_BROAD": "INDEX_JAN_2006_100",
                 "US02Y": "PERCENT_PER_ANNUM", "US10Y": "PERCENT_PER_ANNUM",
                 "US10Y_REAL": "PERCENT_PER_ANNUM"}
        if any(instrument.unit != units[instrument.canonical_id] for instrument in self.instruments):
            raise ValueError("R3 instrument unit mismatch")
        object.__setattr__(self, "instruments", tuple(sorted(self.instruments, key=lambda i: i.canonical_id)))
        if (not isinstance(self.evidence_fingerprints, tuple)
                or len(set(self.evidence_fingerprints)) != len(self.evidence_fingerprints)
                or any(not isinstance(v, str) or len(v) != 64 or any(c not in "0123456789abcdef" for c in v)
                       for v in self.evidence_fingerprints)):
            raise ValueError("unique canonical evidence fingerprints required")
        object.__setattr__(self, "evidence_fingerprints", tuple(sorted(self.evidence_fingerprints)))
        if (not isinstance(self.base_market_state_fingerprint, str)
                or len(self.base_market_state_fingerprint) != 64
                or any(c not in "0123456789abcdef" for c in self.base_market_state_fingerprint)):
            raise ValueError("canonical base MarketState fingerprint required")

    @property
    def fingerprint(self) -> str:
        feature_plan = []
        for instrument in self.instruments:
            name = instrument.canonical_id
            price = name in ("XAUUSD", "XAGUSD", "USD_INDEX_PROXY_FED_BROAD")
            feature_plan.extend(((name, "SIMPLE_RETURN" if price else "BASIS_POINT_CHANGE", None),
                                 (name, "VOLATILITY_SCALED_MOVE" if price else "ROLLING_STD", 5)))
        return _digest(_VERSION + "_SPEC", {
            "version": self.version, "replay_id": self.replay_id, "as_of": _time(self.as_of),
            "horizon": self.horizon.value, "slots": [_time(slot) for slot in self.slots],
            "instruments": [i.fingerprint for i in self.instruments],
            "evidence": list(self.evidence_fingerprints), "r2_policy": self.policy.fingerprint,
            "base_market_state": self.base_market_state_fingerprint,
            "r3_registry": REGISTRY.fingerprint, "r4_features": feature_plan,
            "r5_specs": [AssociationSpec(r.association_hypothesis_id, self.horizon,
                                         hypothesis_version=r.hypothesis_version).fingerprint
                         for c in self.regime_spec.channels for r in c.relationships],
            "r6_specs": [r.fingerprint for c in self.regime_spec.channels for r in c.relationships],
            "r7_specs": [c.fingerprint for c in self.regime_spec.channels],
            "r8_spec": self.regime_spec.fingerprint,
            "r9_attachment": "RAGNATELA_MARKET_STATE_V1_AT_CANDLE_CLOSE",
            "missing_behavior": self.missing_behavior,
        })


@dataclass(frozen=True, slots=True)
class ReplayResult:
    specification_fingerprint: str
    as_of: str
    base_market_state_fingerprint: str
    snapshot_fingerprints: tuple[str, ...]
    feature_fingerprints: tuple[tuple[str, str, str], ...]
    association_fingerprints: tuple[tuple[str, str, str], ...]
    relationship_fingerprints: tuple[tuple[str, str, str], ...]
    channel_fingerprints: tuple[tuple[str, str, str], ...]
    regime_fingerprints: tuple[tuple[str, str, str], ...]
    stage_statuses: tuple[tuple[str, str, str, str], ...]
    context_fingerprint: str
    final_market_state_fingerprint: str
    market_state: MarketState
    regime: RegimeResult

    @property
    def fingerprint(self) -> str:
        return _digest(_VERSION + "_RESULT", {
            "specification": self.specification_fingerprint, "as_of": self.as_of,
            "base_market_state": self.base_market_state_fingerprint,
            "r2": list(self.snapshot_fingerprints), "r4": self.feature_fingerprints,
            "r5": self.association_fingerprints, "r6": self.relationship_fingerprints,
            "r7": self.channel_fingerprints, "r8": self.regime_fingerprints,
            "stage_statuses": self.stage_statuses,
            "r9_context": self.context_fingerprint,
            "final_market_state": self.final_market_state_fingerprint,
        })


def _visible(spec: ReplaySpec, observations: tuple[MarketObservation, ...]) -> dict[str, tuple[MarketObservation, ...]]:
    """Discard post-T facts before R2 so a future-only row cannot change missingness."""
    expected = {i.canonical_id: i for i in spec.instruments}
    allowed = set(spec.evidence_fingerprints)
    by_identity = {}
    for row in observations:
        if not isinstance(row, (CandleObservation, ScalarObservation)):
            raise ValueError("canonical R1 observations required")
        authority = row.availability_authority
        if (authority is not None and authority.precision is AvailabilityPrecision.DATE_LEVEL
                and authority.date >= spec.as_of.date()):
            continue
        if row.available_at is not None and row.available_at > spec.as_of:
            continue
        if (row.evidence_authority is EvidenceAuthority.POINT_IN_TIME_CERTIFIED
                and row.provenance.captured_at > spec.as_of):
            continue
        if row.instrument != expected.get(row.instrument.canonical_id) or row.fingerprint not in allowed:
            raise ValueError("unlisted or incompatible R1 evidence")
        metal = row.instrument.canonical_id in ("XAUUSD", "XAGUSD")
        if (row.frequency is not (Frequency.M5 if spec.horizon is Horizon.INTRADAY else Frequency.D1)
                or (metal and not isinstance(row, CandleObservation))
                or (not metal and not isinstance(row, ScalarObservation))):
            raise ValueError("incompatible R1 evidence frequency or shape")
        if authority is None or row.evidence_authority in (None, EvidenceAuthority.UNKNOWN):
            raise ValueError("unqualified R1 evidence")
        identity = (row.instrument.canonical_id, row.event_time, row.frequency,
                    row.provenance.provider, row.provenance.provider_symbol, row.version)
        previous = by_identity.get(identity)
        if previous is not None and previous.fingerprint != row.fingerprint:
            raise ValueError("conflicting canonical evidence identity")
        by_identity[identity] = row
    grouped = {key: [] for key in expected}
    for row in by_identity.values():
        grouped[row.instrument.canonical_id].append(row)
    return {key: tuple(sorted(rows, key=lambda r: r.fingerprint)) for key, rows in grouped.items()}


def _known(row: MarketObservation, at: datetime) -> bool:
    authority = row.availability_authority
    if authority.precision is AvailabilityPrecision.DATE_LEVEL:
        if authority.date >= at.date():
            return False
    elif row.available_at is not None and row.available_at > at:
        return False
    return (row.evidence_authority is not EvidenceAuthority.POINT_IN_TIME_CERTIFIED
            or row.provenance.captured_at <= at)


def replay(*, specification: ReplaySpec, observations: tuple[MarketObservation, ...],
           base_market_state: MarketState) -> ReplayResult:
    """Rebuild all supplied slots; no provider, clock, local store, or mutable history."""
    if not isinstance(specification, ReplaySpec) or not isinstance(observations, tuple):
        raise ValueError("replay specification and observation tuple required")
    if not isinstance(base_market_state, MarketState) or _cut(base_market_state) != specification.as_of:
        raise ValueError("base MarketState candle must close exactly at replay as_of")
    base_fingerprint = market_state_fingerprint(base_market_state)
    if base_fingerprint != specification.base_market_state_fingerprint:
        raise ValueError("base MarketState differs from replay specification")
    visible = _visible(specification, observations)
    snapshots = tuple(build_snapshot(as_of=at, instruments=specification.instruments,
                                     observations={key: tuple(row for row in rows if _known(row, at))
                                                   for key, rows in visible.items()},
                                     policy=specification.policy)
                      for at in specification.slots)
    drivers = {r.hypothesis.driver_id: r for c in specification.regime_spec.channels
               for r in c.relationships}
    raw = {key: [] for key in ("XAUUSD", *drivers)}
    scaled = {}
    associations = []
    relationships = []
    channels = []
    regimes = []
    features = []
    statuses = []
    for index, at in enumerate(specification.slots):
        prefix = snapshots[:index + 1]
        statuses.extend((_time(at), "R2", item.instrument.canonical_id, item.status.value)
                        for item in snapshots[index].items)
        for instrument_id in raw:
            kind = (FeatureKind.SIMPLE_RETURN if instrument_id in ("XAUUSD", "XAGUSD", "USD_INDEX_PROXY_FED_BROAD")
                    else FeatureKind.BASIS_POINT_CHANGE)
            item = calculate_feature(snapshots=prefix, instrument_id=instrument_id, kind=kind)
            raw[instrument_id].append(item)
            features.append((_time(at), instrument_id + ":" + kind.value, item.fingerprint))
            statuses.append((_time(at), "R4", instrument_id + ":" + kind.value, item.status.value))
        for instrument_id in raw:
            if instrument_id == "XAUUSD" or instrument_id in ("XAGUSD", "USD_INDEX_PROXY_FED_BROAD"):
                kind = FeatureKind.VOLATILITY_SCALED_MOVE
            else:
                kind = FeatureKind.ROLLING_STD
            item = calculate_feature(snapshots=prefix, instrument_id=instrument_id, kind=kind, window=5)
            scaled[instrument_id] = item
            features.append((_time(at), instrument_id + ":" + kind.value + ":5", item.fingerprint))
            statuses.append((_time(at), "R4", instrument_id + ":" + kind.value + ":5", item.status.value))
        current_channels = []
        for channel_spec in specification.regime_spec.channels:
            current_relationships = []
            for relationship_spec in channel_spec.relationships:
                driver_id = relationship_spec.hypothesis.driver_id
                association_spec = AssociationSpec(relationship_spec.association_hypothesis_id,
                                                   specification.horizon,
                                                   hypothesis_version=relationship_spec.hypothesis_version)
                association = analyze_association(
                    specification=association_spec, target_features=tuple(raw["XAUUSD"]),
                    driver_features=tuple(raw[driver_id]), as_of=at)
                associations.append((_time(at), relationship_spec.hypothesis_id, association.fingerprint))
                statuses.append((_time(at), "R5", relationship_spec.hypothesis_id,
                                 association.latest.status.value))
                result = analyze_relationship(
                    specification=relationship_spec, association=association,
                    target_move=scaled["XAUUSD"], driver_move=(scaled[driver_id] if driver_id in
                    ("XAGUSD", "USD_INDEX_PROXY_FED_BROAD") else raw[driver_id][-1]),
                    driver_scale=(scaled[driver_id] if driver_id in
                                  ("US02Y", "US10Y", "US10Y_REAL") else None))
                current_relationships.append(result)
                relationships.append((_time(at), relationship_spec.hypothesis_id, result.fingerprint))
                statuses.append((_time(at), "R6", relationship_spec.hypothesis_id, result.state.value))
            channel = aggregate_channel(specification=channel_spec, as_of=_time(at),
                                        relationships=tuple(current_relationships))
            current_channels.append(channel)
            channels.append((_time(at), channel_spec.channel.value, channel.fingerprint))
            statuses.append((_time(at), "R7", channel_spec.channel.value, channel.state.value))
        regime = describe_regime(specification=specification.regime_spec, as_of=_time(at),
                                 channels=tuple(current_channels), history=tuple(regimes))
        regimes.append(regime)
        statuses.append((_time(at), "R8", specification.horizon.value, regime.state.value))
    final = attach_regime(base_market_state, result=regimes[-1])
    return ReplayResult(
        specification.fingerprint, _time(specification.as_of), base_fingerprint,
        tuple(s.fingerprint for s in snapshots), tuple(features), tuple(associations),
        tuple(relationships), tuple(channels),
        tuple((r.as_of, r.state.value, r.fingerprint) for r in regimes),
        tuple(statuses),
        from_regime(regimes[-1]).fingerprint, market_state_fingerprint(final), final, regimes[-1],
    )
