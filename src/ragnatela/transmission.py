"""R7 observer-only channel summaries of exact R6 evidence."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ragnatela.association import _EVIDENCE_RANK, _PRECISION_RANK, _hash, _instant
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority
from ragnatela.driver_registry import REGISTRY
from ragnatela.hypotheses import Channel, Horizon, SourceStatus
from ragnatela.relationship import RelationshipResult, RelationshipSpec, RelationshipState


_VERSION = "R7_V1"
# One R6 observation contract per active driver. Membership still comes from R3.
_SLICES = {
    "XAGUSD": "XAG_CONFIRMATION",
    "US02Y": "US02Y_POLICY",
    "US10Y": "US10Y_NOMINAL",
    "US10Y_REAL": "US10Y_REAL_OPPORTUNITY_COST",
    "USD_INDEX_PROXY_FED_BROAD": "FED_BROAD_USD_INVERSE",
}


class ChannelState(str, Enum):
    COHERENT = "COHERENT"
    MIXED = "MIXED"
    CONFLICTING = "CONFLICTING"
    WEAKENING = "WEAKENING"
    INSUFFICIENT = "INSUFFICIENT"
    UNDEFINED = "UNDEFINED"


class ChannelStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ChannelSpec:
    channel: Channel
    horizon: Horizon
    relationships: tuple[RelationshipSpec, ...]
    version: str = _VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.channel, Channel) or not isinstance(self.horizon, Horizon) or self.version != _VERSION:
            raise ValueError("invalid R7 channel specification")
        active = tuple(sorted(d.driver_id for d in REGISTRY.drivers if d.channel is self.channel
                              and d.source_status is SourceStatus.HISTORICAL_REPRESENTATION))
        expected = tuple(_SLICES[driver_id] for driver_id in active) if active and all(
            driver_id in _SLICES for driver_id in active) else ()
        if not expected or not isinstance(self.relationships, tuple) or len(self.relationships) != len(active):
            raise ValueError("channel has no complete R6 observation specification")
        if any(not isinstance(spec, RelationshipSpec) for spec in self.relationships):
            raise ValueError("invalid R6 specification")
        by_driver = {spec.hypothesis.driver_id: spec for spec in self.relationships}
        if (len(by_driver) != len(active) or tuple(sorted(by_driver)) != active
                or any(by_driver[driver_id].hypothesis_id != hypothesis_id
                       or by_driver[driver_id].horizon is not self.horizon
                       for driver_id, hypothesis_id in zip(active, expected))):
            raise ValueError("R3 membership or R6 horizon mismatch")
        object.__setattr__(self, "relationships", tuple(by_driver[driver_id] for driver_id in active))

    @classmethod
    def for_channel(cls, channel: Channel, horizon: Horizon) -> ChannelSpec:
        if not isinstance(channel, Channel) or not isinstance(horizon, Horizon):
            raise ValueError("canonical channel and horizon required")
        active = sorted(d.driver_id for d in REGISTRY.drivers if d.channel is channel
                        and d.source_status is SourceStatus.HISTORICAL_REPRESENTATION)
        if not active or any(driver_id not in _SLICES for driver_id in active):
            raise ValueError("channel has no complete R6 observation specification")
        return cls(channel, horizon, tuple(RelationshipSpec(_SLICES[d], horizon) for d in active))

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_CHANNEL_SPEC_V1", {
            "version": self.version, "registry": REGISTRY.fingerprint,
            "channel": self.channel.value, "horizon": self.horizon.value,
            "relationships": [spec.fingerprint for spec in self.relationships],
            "rule": "CONFLICT_THEN_COVERAGE_THEN_WEAKENING_THEN_MIXED_V1",
        })


@dataclass(frozen=True, slots=True)
class ChannelConflict:
    left_driver_id: str
    left_r6_id: str
    right_driver_id: str
    right_r6_id: str
    left_state: RelationshipState
    right_state: RelationshipState
    nature: str
    horizon: Horizon
    eligible_count: int
    active_count: int
    evidence_authority: EvidenceAuthority | None
    availability_precision: AvailabilityPrecision | None

    def payload(self) -> dict:
        return {"left_driver_id": self.left_driver_id, "left_r6_id": self.left_r6_id,
                "right_driver_id": self.right_driver_id, "right_r6_id": self.right_r6_id,
                "left_state": self.left_state.value, "right_state": self.right_state.value,
                "nature": self.nature, "horizon": self.horizon.value,
                "eligible_count": self.eligible_count, "active_count": self.active_count,
                "evidence_authority": None if self.evidence_authority is None else self.evidence_authority.value,
                "availability_precision": None if self.availability_precision is None else self.availability_precision.value}


@dataclass(frozen=True, slots=True)
class ChannelResult:
    specification: ChannelSpec
    as_of: str
    state: ChannelState
    status: ChannelStatus
    registered_drivers: tuple[str, ...]
    active_drivers: tuple[str, ...]
    deferred_drivers: tuple[str, ...]
    eligible_drivers: tuple[str, ...]
    coverage: tuple[int, int]  # eligible active drivers / all active drivers; not a vote
    missing_drivers: tuple[str, ...]
    undefined_drivers: tuple[str, ...]
    contributing: tuple[tuple[str, str, str, str], ...]  # driver, R3, R6 spec, R6 result
    conflicts: tuple[ChannelConflict, ...]
    redundant_pairs: tuple[tuple[str, str], ...]
    weakening_drivers: tuple[str, ...]
    observation_states: tuple[tuple[str, RelationshipState], ...]
    evidence_authority: EvidenceAuthority | None
    availability_precision: AvailabilityPrecision | None
    stale: bool
    prior_date: bool

    @property
    def result_id(self) -> str:
        return f"{self.specification.channel.value}_{self.specification.horizon.value}_CHANNEL_{self.specification.version}"

    @property
    def version(self) -> str:
        return self.specification.version

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_CHANNEL_RESULT_V1", {
            "result_id": self.result_id, "version": self.version,
            "specification": self.specification.fingerprint, "as_of": self.as_of,
            "state": self.state.value, "status": self.status.value,
            "registered": list(self.registered_drivers), "active": list(self.active_drivers),
            "deferred": list(self.deferred_drivers), "eligible": list(self.eligible_drivers),
            "coverage": list(self.coverage),
            "missing": list(self.missing_drivers), "undefined": list(self.undefined_drivers),
            "contributing": [list(item) for item in self.contributing],
            "conflicts": [item.payload() for item in self.conflicts],
            "redundant_pairs": [list(item) for item in self.redundant_pairs],
            "weakening": list(self.weakening_drivers),
            "observations": [[driver, state.value] for driver, state in self.observation_states],
            "evidence_authority": None if self.evidence_authority is None else self.evidence_authority.value,
            "availability_precision": None if self.availability_precision is None else self.availability_precision.value,
            "stale": self.stale, "prior_date": self.prior_date,
        })


def _classify(states: tuple[RelationshipState, ...], incomplete: bool,
              weakening: bool) -> ChannelState:
    """Conflict survives missingness; coverage and weakening remain orthogonal fields."""
    if RelationshipState.CONFIRMING in states and RelationshipState.DIVERGENT in states:
        return ChannelState.CONFLICTING
    if not states:
        return ChannelState.UNDEFINED
    if incomplete:
        return ChannelState.INSUFFICIENT
    if weakening:
        return ChannelState.WEAKENING
    if RelationshipState.NON_CONFIRMING in states:
        return ChannelState.MIXED
    return ChannelState.COHERENT


def aggregate_channel(*, specification: ChannelSpec, as_of: str,
                      relationships: tuple[RelationshipResult, ...]) -> ChannelResult:
    """Summarize one compatible R3 channel/horizon without counts as votes."""
    if not isinstance(specification, ChannelSpec) or not isinstance(relationships, tuple):
        raise ValueError("R7 specification and R6 tuple required")
    instant = _instant(as_of)
    if instant.isoformat(timespec="microseconds").replace("+00:00", "Z") != as_of:
        raise ValueError("canonical UTC as_of required")
    registered = tuple(d for d in REGISTRY.drivers if d.channel is specification.channel)
    active = tuple(sorted(d.driver_id for d in registered
                          if d.source_status is SourceStatus.HISTORICAL_REPRESENTATION))
    deferred = tuple(sorted(d.driver_id for d in registered if d.driver_id not in active))
    expected = {s.hypothesis.driver_id: s for s in specification.relationships}
    supplied: dict[str, RelationshipResult] = {}
    for result in relationships:
        if not isinstance(result, RelationshipResult):
            raise ValueError("exact R6 results required")
        driver = result.specification.hypothesis.driver_id
        spec = expected.get(driver)
        if (spec is None or driver in supplied or result.specification.fingerprint != spec.fingerprint
                or result.specification.hypothesis.fingerprint != spec.hypothesis.fingerprint
                or result.association.specification.hypothesis.fingerprint
                != next(h.fingerprint for h in REGISTRY.hypotheses
                        if h.hypothesis_id == spec.association_hypothesis_id and h.version == spec.hypothesis_version)
                or result.association.specification.hypothesis_id != spec.association_hypothesis_id
                or result.association.specification.horizon is not specification.horizon
                or result.as_of != as_of or result.association.as_of != as_of):
            raise ValueError("R3/R6 identity, horizon or as_of mismatch")
        supplied[driver] = result
    missing = tuple(d for d in active if d not in supplied)
    undefined = tuple(d for d in active if d in supplied and (
        supplied[d].observation_state is RelationshipState.UNDEFINED
        or supplied[d].evidence_authority in (None, EvidenceAuthority.UNKNOWN)
        or supplied[d].availability_precision in (None, AvailabilityPrecision.UNKNOWN)))
    eligible = tuple(d for d in active if d in supplied and d not in undefined)
    # R3 confounders expose overlap; this is metadata, never a voting weight.
    by_id = {d.driver_id: d for d in registered}
    redundant = tuple((left, right) for index, left in enumerate(active)
                      for right in active[index + 1:]
                      if right in by_id[left].confounders or left in by_id[right].confounders)
    weakening = tuple(d for d in active if d in supplied
                      and supplied[d].state is RelationshipState.RELATIONSHIP_WEAKENING)
    states = tuple(supplied[d].observation_state for d in eligible)
    conflicts = tuple(ChannelConflict(
        left, supplied[left].fingerprint, right, supplied[right].fingerprint,
        supplied[left].observation_state, supplied[right].observation_state,
        "CONFIRMING_VS_DIVERGENT", specification.horizon, len(eligible), len(active),
        max((supplied[left].evidence_authority, supplied[right].evidence_authority), key=_EVIDENCE_RANK.get),
        max((supplied[left].availability_precision, supplied[right].availability_precision), key=_PRECISION_RANK.get),
    ) for index, left in enumerate(eligible) for right in eligible[index + 1:]
        if {supplied[left].observation_state, supplied[right].observation_state}
        == {RelationshipState.CONFIRMING, RelationshipState.DIVERGENT})
    state = _classify(states, bool(missing or undefined), bool(weakening))
    status = (ChannelStatus.COMPLETE if len(eligible) == len(active) else
              ChannelStatus.PARTIAL if supplied else ChannelStatus.UNAVAILABLE)
    evidence = tuple(r.evidence_authority or EvidenceAuthority.UNKNOWN for r in supplied.values())
    precision = tuple(r.availability_precision or AvailabilityPrecision.UNKNOWN for r in supplied.values())
    return ChannelResult(
        specification, as_of, state, status, tuple(sorted(by_id)), active, deferred,
        eligible, (len(eligible), len(active)), missing, undefined,
        tuple((d, expected[d].hypothesis.fingerprint, expected[d].fingerprint,
               supplied[d].fingerprint) for d in active if d in supplied),
        conflicts, redundant, weakening,
        tuple((d, supplied[d].observation_state) for d in active if d in supplied),
        max(evidence, key=_EVIDENCE_RANK.get) if evidence else None,
        max(precision, key=_PRECISION_RANK.get) if precision else None,
        any(r.stale for r in supplied.values()), any(r.prior_date for r in supplied.values()),
    )
