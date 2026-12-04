"""Versioned, observer-only definitions of proposed XAU driver research."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import re

from ragnatela.canonical import canonical_json_bytes
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, InstrumentKind


_ID = re.compile(r"^[A-Z][A-Z0-9_]*$")
_VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


def _identifier(value: str) -> None:
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise ValueError("expected uppercase identifier")


def _statement(value: str) -> None:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("expected nonempty trimmed statement")


def _statements(values: tuple[str, ...], *, required: bool = False) -> None:
    if (not isinstance(values, tuple) or (required and not values)
            or len(set(values)) != len(values)):
        raise ValueError("expected unique statement tuple")
    for value in values:
        _statement(value)


def _fingerprint(domain: str, payload: dict) -> str:
    return sha256(canonical_json_bytes({"domain": domain, "payload": payload})).hexdigest()


class Channel(str, Enum):
    USD = "USD"
    RATES = "RATES"
    PRECIOUS_METALS = "PRECIOUS_METALS"
    RISK = "RISK"
    INFLATION_EXPECTATIONS = "INFLATION_EXPECTATIONS"


class ResearchStatus(str, Enum):
    CORE_RESEARCH = "CORE_RESEARCH"
    CONTEXT_RESEARCH = "CONTEXT_RESEARCH"
    CANDIDATE = "CANDIDATE"
    DEFERRED = "DEFERRED"


class SourceStatus(str, Enum):
    HISTORICAL_REPRESENTATION = "HISTORICAL_REPRESENTATION"
    SOURCE_CANDIDATE = "SOURCE_CANDIDATE"
    DERIVED_CANDIDATE = "DERIVED_CANDIDATE"
    DEFERRED = "DEFERRED"


class Relationship(str, Enum):
    CONTEMPORANEOUS_ASSOCIATION = "CONTEMPORANEOUS_ASSOCIATION"
    LAGGED_ASSOCIATION = "LAGGED_ASSOCIATION"
    CONFIRMATION = "CONFIRMATION"
    DIVERGENCE = "DIVERGENCE"
    RELATIVE_STRENGTH = "RELATIVE_STRENGTH"
    REGIME_CONDITIONING = "REGIME_CONDITIONING"


class ExpectedSign(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    REGIME_DEPENDENT = "REGIME_DEPENDENT"
    UNSPECIFIED = "UNSPECIFIED"


class Horizon(str, Enum):
    INTRADAY = "INTRADAY"
    SESSION = "SESSION"
    DAILY = "DAILY"
    MULTI_DAY = "MULTI_DAY"


class Feasibility(str, Enum):
    R1_R2_RESEARCH_ONLY = "R1_R2_RESEARCH_ONLY"
    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True, slots=True)
class Driver:
    driver_id: str
    channel: Channel
    kind: InstrumentKind
    source_status: SourceStatus
    research_status: ResearchStatus
    source_identity: str
    rationale: str
    provenance: str
    confounders: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.driver_id)
        if self.driver_id == "XAUUSD":
            raise ValueError("XAUUSD is the response target, not a driver")
        for value, cls in ((self.channel, Channel), (self.kind, InstrumentKind),
                           (self.source_status, SourceStatus), (self.research_status, ResearchStatus)):
            if not isinstance(value, cls):
                raise ValueError("invalid driver classification")
        if (self.kind is InstrumentKind.DERIVED) != (self.source_status is SourceStatus.DERIVED_CANDIDATE):
            raise ValueError("derived identity requires derived candidate source status")
        if self.source_status is SourceStatus.DEFERRED and self.research_status is not ResearchStatus.DEFERRED:
            raise ValueError("deferred source must be deferred research")
        for value in (self.source_identity, self.rationale, self.provenance):
            _statement(value)
        _statements(self.confounders)

    def payload(self) -> dict:
        return {"driver_id": self.driver_id, "channel": self.channel.value,
                "kind": self.kind.value, "source_status": self.source_status.value,
                "research_status": self.research_status.value,
                "source_identity": self.source_identity, "rationale": self.rationale,
                "provenance": self.provenance, "confounders": list(self.confounders)}

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_DRIVER_V1", self.payload())


@dataclass(frozen=True, slots=True)
class HorizonPlan:
    horizon: Horizon
    minimum_precision: AvailabilityPrecision
    minimum_evidence: EvidenceAuthority
    feasibility: Feasibility
    limitation: str

    def __post_init__(self) -> None:
        for value, cls in ((self.horizon, Horizon), (self.minimum_precision, AvailabilityPrecision),
                           (self.minimum_evidence, EvidenceAuthority), (self.feasibility, Feasibility)):
            if not isinstance(value, cls):
                raise ValueError("invalid horizon authority")
        if self.minimum_precision is AvailabilityPrecision.UNKNOWN or self.minimum_evidence is EvidenceAuthority.UNKNOWN:
            raise ValueError("unknown authority cannot qualify a test")
        if self.horizon in (Horizon.INTRADAY, Horizon.SESSION) and self.minimum_precision is AvailabilityPrecision.DATE_LEVEL:
            raise ValueError("date-level authority cannot qualify intraday or session tests")
        _statement(self.limitation)

    def payload(self) -> dict:
        return {"horizon": self.horizon.value, "minimum_precision": self.minimum_precision.value,
                "minimum_evidence": self.minimum_evidence.value,
                "feasibility": self.feasibility.value, "limitation": self.limitation}


@dataclass(frozen=True, slots=True)
class Hypothesis:
    hypothesis_id: str
    version: str
    target_id: str
    driver_id: str
    channel: Channel
    relationship: Relationship
    expected_sign: ExpectedSign
    horizons: tuple[HorizonPlan, ...]
    rationale: str
    test_statement: str
    null_hypothesis: str
    rejection_criteria: tuple[str, ...]
    promotion_criteria: tuple[str, ...]
    provenance: str
    session_qualifiers: tuple[str, ...] = ()
    regime_qualifiers: tuple[str, ...] = ()
    confounders: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.hypothesis_id)
        if not isinstance(self.version, str) or _VERSION.fullmatch(self.version) is None:
            raise ValueError("hypothesis version must be semantic version")
        if self.target_id != "XAUUSD":
            raise ValueError("R3 hypotheses must target XAUUSD")
        _identifier(self.driver_id)
        if self.driver_id == self.target_id:
            raise ValueError("target cannot be its own external driver")
        if not isinstance(self.channel, Channel) or not isinstance(self.relationship, Relationship) or not isinstance(self.expected_sign, ExpectedSign):
            raise ValueError("invalid hypothesis classification")
        if (not isinstance(self.horizons, tuple) or not self.horizons
                or any(not isinstance(plan, HorizonPlan) for plan in self.horizons)
                or len({plan.horizon for plan in self.horizons}) != len(self.horizons)):
            raise ValueError("hypothesis requires distinct horizons")
        for value in (self.rationale, self.test_statement, self.null_hypothesis, self.provenance):
            _statement(value)
        _statements(self.rejection_criteria, required=True)
        _statements(self.promotion_criteria, required=True)
        for values in (self.session_qualifiers, self.regime_qualifiers, self.confounders):
            _statements(values)

    def payload(self) -> dict:
        return {"hypothesis_id": self.hypothesis_id, "version": self.version,
                "target_id": self.target_id, "driver_id": self.driver_id,
                "channel": self.channel.value, "relationship": self.relationship.value,
                "expected_sign": self.expected_sign.value,
                "horizons": [plan.payload() for plan in sorted(self.horizons, key=lambda p: p.horizon.value)],
                "rationale": self.rationale, "test_statement": self.test_statement,
                "null_hypothesis": self.null_hypothesis,
                "rejection_criteria": list(self.rejection_criteria),
                "promotion_criteria": list(self.promotion_criteria),
                "provenance": self.provenance,
                "session_qualifiers": list(self.session_qualifiers),
                "regime_qualifiers": list(self.regime_qualifiers),
                "confounders": list(self.confounders)}

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_HYPOTHESIS_V1", self.payload())


@dataclass(frozen=True, slots=True)
class ResearchRegistry:
    version: str
    drivers: tuple[Driver, ...]
    hypotheses: tuple[Hypothesis, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.version, str) or _VERSION.fullmatch(self.version) is None:
            raise ValueError("registry version must be semantic version")
        if (not isinstance(self.drivers, tuple) or any(not isinstance(d, Driver) for d in self.drivers)
                or not isinstance(self.hypotheses, tuple) or any(not isinstance(h, Hypothesis) for h in self.hypotheses)):
            raise ValueError("invalid registry members")
        drivers = {driver.driver_id: driver for driver in self.drivers}
        if len(drivers) != len(self.drivers):
            raise ValueError("duplicate driver identity")
        if len({(h.hypothesis_id, h.version) for h in self.hypotheses}) != len(self.hypotheses):
            raise ValueError("duplicate hypothesis identity/version")
        for hypothesis in self.hypotheses:
            driver = drivers.get(hypothesis.driver_id)
            if driver is None or driver.channel is not hypothesis.channel:
                raise ValueError("hypothesis driver/channel mismatch")
            if (driver.source_status is not SourceStatus.HISTORICAL_REPRESENTATION
                    and any(plan.feasibility is Feasibility.R1_R2_RESEARCH_ONLY for plan in hypothesis.horizons)):
                raise ValueError("unavailable source cannot be R1/R2 feasible")
        object.__setattr__(self, "drivers", tuple(sorted(self.drivers, key=lambda d: d.driver_id)))
        object.__setattr__(self, "hypotheses", tuple(sorted(self.hypotheses, key=lambda h: (h.hypothesis_id, h.version))))

    def payload(self) -> dict:
        return {"version": self.version, "drivers": [d.payload() for d in self.drivers],
                "hypotheses": [h.payload() for h in self.hypotheses]}

    @property
    def fingerprint(self) -> str:
        return _fingerprint("RAGNATELA_RESEARCH_REGISTRY_V1", self.payload())
