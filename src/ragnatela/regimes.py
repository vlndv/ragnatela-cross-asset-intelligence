"""R8 descriptive regimes over compatible R7 channel results only."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ragnatela.association import _EVIDENCE_RANK, _PRECISION_RANK, _hash, _instant
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority
from ragnatela.driver_registry import REGISTRY
from ragnatela.hypotheses import Channel, Horizon, SourceStatus
from ragnatela.transmission import ChannelResult, ChannelSpec, ChannelState, ChannelStatus


_VERSION = "R8_V1"
_LAYERS = {Horizon.DAILY: (Channel.RATES, Channel.USD),
           Horizon.INTRADAY: (Channel.PRECIOUS_METALS,)}
_VALID = ("COHERENT", "FRAGMENTED")


class RegimeState(str, Enum):
    COHERENT = "COHERENT"
    FRAGMENTED = "FRAGMENTED"
    TRANSITIONING = "TRANSITIONING"
    INSUFFICIENT = "INSUFFICIENT"
    UNDEFINED = "UNDEFINED"


@dataclass(frozen=True, slots=True)
class RegimeSpec:
    horizon: Horizon
    channels: tuple[ChannelSpec, ...]
    version: str = _VERSION

    def __post_init__(self) -> None:
        if self.version != _VERSION or self.horizon not in _LAYERS or not isinstance(self.channels, tuple):
            raise ValueError("invalid R8 horizon or version")
        expected = tuple(ChannelSpec.for_channel(c, self.horizon) for c in _LAYERS[self.horizon])
        if tuple(c.fingerprint for c in self.channels) != tuple(c.fingerprint for c in expected):
            raise ValueError("R8 requires exact same-horizon R7 specifications")

    @classmethod
    def for_horizon(cls, horizon: Horizon) -> RegimeSpec:
        if horizon not in _LAYERS:
            raise ValueError("R8 V1 has no compatible channel layer")
        return cls(horizon, tuple(ChannelSpec.for_channel(c, horizon) for c in _LAYERS[horizon]))

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_REGIME_SPEC_V1", {
            "version": self.version, "registry": REGISTRY.fingerprint,
            "horizon": self.horizon.value,
            "channels": [c.fingerprint for c in self.channels],
            "rule": "TWO_ELIGIBLE_CHANNELS_CONFLICT_FIRST_V1",
            "transition": "TWO_CONSECUTIVE_NEW_VALID_SLOTS_AFTER_TWO_OLD_V1",
            "persistence": "CONSECUTIVE_SUPPLIED_VALID_SLOTS_NO_CALENDAR_CLAIM_V1",
        })


@dataclass(frozen=True, slots=True)
class RegimeConflict:
    left_channel: Channel
    left_r7_id: str
    left_r7_fingerprint: str
    right_channel: Channel
    right_r7_id: str
    right_r7_fingerprint: str
    nature: str

    def payload(self) -> dict:
        return {"left_channel": self.left_channel.value, "left_r7_id": self.left_r7_id,
                "left_r7_fingerprint": self.left_r7_fingerprint,
                "right_channel": self.right_channel.value, "right_r7_id": self.right_r7_id,
                "right_r7_fingerprint": self.right_r7_fingerprint,
                "nature": self.nature}


@dataclass(frozen=True, slots=True)
class RegimeTransition:
    from_state: RegimeState
    to_state: RegimeState
    previous_r8_id: str
    current_r8_id: str
    prior_persistence: int
    changed_channels: tuple[Channel, ...]

    def payload(self) -> dict:
        return {"from_state": self.from_state.value, "to_state": self.to_state.value,
                "previous_r8_id": self.previous_r8_id, "current_r8_id": self.current_r8_id,
                "prior_persistence": self.prior_persistence,
                "changed_channels": [c.value for c in self.changed_channels]}


@dataclass(frozen=True, slots=True)
class RegimeResult:
    specification: RegimeSpec
    as_of: str
    state: RegimeState
    configuration: RegimeState
    registered_channels: tuple[Channel, ...]
    active_channels: tuple[Channel, ...]
    horizon_excluded_channels: tuple[Channel, ...]
    eligible_channels: tuple[Channel, ...]
    contributing_channels: tuple[Channel, ...]
    insufficient_channels: tuple[Channel, ...]
    undefined_channels: tuple[Channel, ...]
    missing_channels: tuple[Channel, ...]
    deferred_channels: tuple[Channel, ...]
    coverage: tuple[int, int]
    r7_links: tuple[tuple[Channel, str, str, str], ...]  # channel, R7 ID, spec, result hash
    channel_configurations: tuple[tuple[Channel, str, str, tuple[tuple[str, str], ...]], ...]
    conflicts: tuple[RegimeConflict, ...]
    conflicting_channels: tuple[Channel, ...]
    r7_conflicts: tuple[tuple[Channel, str, str, str], ...]  # channel, R7, left R6, right R6
    single_driver_channels: tuple[Channel, ...]
    persistence: int
    transition: RegimeTransition | None
    evidence_authority: EvidenceAuthority | None
    availability_precision: AvailabilityPrecision | None
    stale_channels: tuple[Channel, ...]
    prior_date_channels: tuple[Channel, ...]

    @property
    def evidence_support(self) -> dict:
        """Structural evidence diagnostics, with no weighted confidence or outcome probability."""
        return {"eligible_channels": len(self.eligible_channels),
                "active_channels": len(self.active_channels),
                "contributing_channels": len(self.contributing_channels),
                "single_driver_channels": len(self.single_driver_channels),
                "insufficient_channels": len(self.insufficient_channels),
                "undefined_channels": len(self.undefined_channels),
                "conflicting_channels": len(self.conflicting_channels),
                "persistence_slots": self.persistence}

    @property
    def result_id(self) -> str:
        return f"{self.specification.horizon.value}_REGIME_{self.specification.version}_{self.as_of}"

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_REGIME_RESULT_V1", {
            "id": self.result_id, "specification": self.specification.fingerprint,
            "as_of": self.as_of, "state": self.state.value,
            "configuration": self.configuration.value,
            "registered": [c.value for c in self.registered_channels],
            "active": [c.value for c in self.active_channels],
            "horizon_excluded": [c.value for c in self.horizon_excluded_channels],
            "eligible": [c.value for c in self.eligible_channels],
            "contributing": [c.value for c in self.contributing_channels],
            "insufficient": [c.value for c in self.insufficient_channels],
            "undefined": [c.value for c in self.undefined_channels],
            "missing": [c.value for c in self.missing_channels],
            "deferred": [c.value for c in self.deferred_channels],
            "coverage": list(self.coverage),
            "r7_links": [[c.value, identifier, s, r] for c, identifier, s, r in self.r7_links],
            "channel_configurations": [[c.value, state, status, list(observations)]
                                       for c, state, status, observations in self.channel_configurations],
            "conflicts": [c.payload() for c in self.conflicts],
            "conflicting_channels": [c.value for c in self.conflicting_channels],
            "r7_conflicts": [[c.value, r7, l, r] for c, r7, l, r in self.r7_conflicts],
            "single_driver": [c.value for c in self.single_driver_channels],
            "evidence_support": self.evidence_support,
            "persistence": self.persistence,
            "transition": None if self.transition is None else self.transition.payload(),
            "authority": None if self.evidence_authority is None else self.evidence_authority.value,
            "precision": None if self.availability_precision is None else self.availability_precision.value,
            "stale": [c.value for c in self.stale_channels],
            "prior_date": [c.value for c in self.prior_date_channels],
        })


def _canonical_as_of(value: str) -> None:
    instant = _instant(value)
    if instant.isoformat(timespec="microseconds").replace("+00:00", "Z") != value:
        raise ValueError("canonical UTC as_of required")


def _configuration(rows: dict[Channel, ChannelResult], eligible: tuple[Channel, ...],
                   undefined: tuple[Channel, ...]) -> tuple[RegimeState, tuple[RegimeConflict, ...]]:
    if len(eligible) < 2:
        return (RegimeState.UNDEFINED if not eligible and undefined else RegimeState.INSUFFICIENT), ()
    conflicts = []
    for index, left in enumerate(eligible):
        for right in eligible[index + 1:]:
            a, b = rows[left], rows[right]
            a_states = {state for _, state in a.observation_states}
            b_states = {state for _, state in b.observation_states}
            if a_states != b_states:
                conflicts.append(RegimeConflict(left, a.result_id, a.fingerprint,
                                                right, b.result_id, b.fingerprint,
                                                "R7_OBSERVATION_CONFIGURATION_DIFFERS"))
    if conflicts or any(rows[c].state is not ChannelState.COHERENT for c in eligible):
        return RegimeState.FRAGMENTED, tuple(conflicts)
    return RegimeState.COHERENT, ()


def _changed(previous: RegimeResult, rows: dict[Channel, ChannelResult]) -> tuple[Channel, ...]:
    old = {c: (state, status, observations)
           for c, state, status, observations in previous.channel_configurations}
    return tuple(c for c in sorted(rows, key=lambda c: c.value) if old.get(c) !=
                 (rows[c].state.value, rows[c].status.value,
                  tuple((d, s.value) for d, s in rows[c].observation_states)))


def describe_regime(*, specification: RegimeSpec, as_of: str,
                    channels: tuple[ChannelResult, ...],
                    history: tuple[RegimeResult, ...] = ()) -> RegimeResult:
    """Classify supplied, compatible R7 observations; history is explicit and causal."""
    if not isinstance(specification, RegimeSpec) or not isinstance(channels, tuple) or not isinstance(history, tuple):
        raise ValueError("R8 specification and immutable input tuples required")
    _canonical_as_of(as_of)
    expected = {s.channel: s for s in specification.channels}
    rows: dict[Channel, ChannelResult] = {}
    for row in channels:
        if not isinstance(row, ChannelResult):
            raise ValueError("exact R7 results required")
        channel = row.specification.channel
        if (channel not in expected or channel in rows or row.specification.fingerprint != expected[channel].fingerprint
                or row.as_of != as_of):
            raise ValueError("R7 channel identity, horizon or as_of mismatch")
        rows[channel] = row
    previous_time = None
    for prior in history:
        if not isinstance(prior, RegimeResult) or prior.specification.fingerprint != specification.fingerprint:
            raise ValueError("R8 history identity mismatch")
        _canonical_as_of(prior.as_of)
        instant = _instant(prior.as_of)
        if (previous_time is not None and instant <= previous_time) or instant >= _instant(as_of):
            raise ValueError("R8 history must be strictly past and ordered")
        previous_time = instant
    active = tuple(expected)
    registered = tuple(sorted(Channel, key=lambda c: c.value))
    excluded = tuple(c for c in registered if c not in active and any(
        d.channel is c and d.source_status is SourceStatus.HISTORICAL_REPRESENTATION for d in REGISTRY.drivers))
    deferred = tuple(c for c in registered if c not in active and c not in excluded)
    missing = tuple(c for c in active if c not in rows)
    undefined = tuple(c for c in active if c in rows and (rows[c].state is ChannelState.UNDEFINED or
        rows[c].evidence_authority in (None, EvidenceAuthority.UNKNOWN) or
        rows[c].availability_precision in (None, AvailabilityPrecision.UNKNOWN)))
    eligible = tuple(c for c in active if c in rows and c not in undefined and
                     rows[c].status is ChannelStatus.COMPLETE and rows[c].coverage[0] == rows[c].coverage[1]
                     and rows[c].coverage[1] > 0 and rows[c].state is not ChannelState.INSUFFICIENT)
    insufficient = tuple(c for c in active if c in rows and c not in eligible and c not in undefined)
    configuration, conflicts = _configuration(rows, eligible, undefined)
    contributing = eligible if configuration in (RegimeState.COHERENT, RegimeState.FRAGMENTED) else ()
    evidence = tuple(rows[c].evidence_authority for c in contributing)
    precision = tuple(rows[c].availability_precision for c in contributing)
    persistence = 0
    if configuration.value in _VALID:
        persistence = 1
        for prior in reversed(history):
            if prior.configuration is not configuration:
                break
            persistence += 1
    transition = None
    state = configuration
    if configuration.value in _VALID and len(history) >= 3 and persistence == 2:
        first_new, last_old, before_old = history[-1], history[-2], history[-3]
        if (first_new.configuration is configuration and last_old.configuration.value in _VALID
                and last_old.configuration is not configuration
                and before_old.configuration is last_old.configuration):
            prior_run = 1
            for prior in reversed(history[:-2]):
                if prior.configuration is not last_old.configuration:
                    break
                prior_run += 1
            state = RegimeState.TRANSITIONING
            transition = RegimeTransition(last_old.configuration, configuration,
                                          last_old.result_id, f"{specification.horizon.value}_REGIME_{_VERSION}_{as_of}",
                                          prior_run, _changed(last_old, rows))
    return RegimeResult(
        specification, as_of, state, configuration, registered, active, excluded, eligible,
        contributing, insufficient, undefined, missing, deferred, (len(eligible), len(active)),
        tuple((c, rows[c].result_id, rows[c].specification.fingerprint, rows[c].fingerprint)
              for c in active if c in rows),
        tuple((c, rows[c].state.value, rows[c].status.value,
               tuple((d, s.value) for d, s in rows[c].observation_states))
              for c in active if c in rows),
        conflicts,
        tuple(c for c in active if c in rows and (
            rows[c].state in (ChannelState.CONFLICTING, ChannelState.MIXED, ChannelState.WEAKENING)
            or any(c in (pair.left_channel, pair.right_channel) for pair in conflicts))),
        tuple((c, rows[c].fingerprint, conflict.left_r6_id, conflict.right_r6_id)
              for c in active if c in rows
              for conflict in rows[c].conflicts),
        tuple(c for c in active if c in rows and len(rows[c].active_drivers) == 1),
        persistence, transition,
        max(evidence, key=_EVIDENCE_RANK.get) if evidence else None,
        max(precision, key=_PRECISION_RANK.get) if precision else None,
        tuple(c for c in active if c in rows and rows[c].stale),
        tuple(c for c in active if c in rows and rows[c].prior_date),
    )
