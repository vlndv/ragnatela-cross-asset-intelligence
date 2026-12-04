"""R6 observer-only relationship states from exact R3, R4 and R5 evidence."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum

from ragnatela.association import (
    AssociationResult, AssociationStatus, MeasuredSign, _EVIDENCE_RANK,
    _PRECISION_RANK, _hash,
)
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, Frequency, _decimal
from ragnatela.driver_registry import REGISTRY
from ragnatela.features import Feature, FeatureKind, FeatureStatus
from ragnatela.hypotheses import ExpectedSign, Feasibility, Horizon


_VERSION = "R6_V1"
_MATERIAL = Decimal("1")  # one R4 volatility unit, predeclared without outcome fitting
_ASSOCIATION = {
    "XAG_CONFIRMATION": "XAG_CONFIRMATION",
    "XAG_RELATIVE_STRENGTH": "XAG_CONFIRMATION",
    "XAG_DIVERGENCE": "XAG_CONFIRMATION",
    "US02Y_POLICY": "US02Y_POLICY",
    "US10Y_NOMINAL": "US10Y_NOMINAL",
    "US10Y_REAL_OPPORTUNITY_COST": "US10Y_REAL_OPPORTUNITY_COST",
    "FED_BROAD_USD_INVERSE": "FED_BROAD_USD_INVERSE",
}


class RelationshipState(str, Enum):
    CONFIRMING = "CONFIRMING"
    NON_CONFIRMING = "NON_CONFIRMING"
    DIVERGENT = "DIVERGENT"
    RELATIONSHIP_WEAKENING = "RELATIONSHIP_WEAKENING"
    UNDEFINED = "UNDEFINED"


@dataclass(frozen=True, slots=True)
class RelationshipSpec:
    hypothesis_id: str
    horizon: Horizon
    hypothesis_version: str = "1.0.0"
    material_threshold: Decimal = _MATERIAL
    version: str = _VERSION

    def __post_init__(self) -> None:
        if self.version != _VERSION or self.material_threshold != _MATERIAL or type(self.material_threshold) is not Decimal:
            raise ValueError("R6 V1 requires one standardized volatility unit")
        if self.hypothesis_id not in _ASSOCIATION:
            raise ValueError("R3 hypothesis has no R6 descriptive slice")
        hypothesis = self.hypothesis
        plan = next((p for p in hypothesis.horizons if p.horizon is self.horizon), None)
        if plan is None or plan.feasibility is not Feasibility.R1_R2_RESEARCH_ONLY:
            raise ValueError("R3 horizon lacks R6 authority")
        if self.hypothesis_id.startswith("XAG_") and self.horizon is not Horizon.INTRADAY:
            raise ValueError("XAG R6 requires M5 intraday horizon")
        if not self.hypothesis_id.startswith("XAG_") and self.horizon is not Horizon.DAILY:
            raise ValueError("Board R6 is date-level daily only")

    @property
    def hypothesis(self):
        match = next((h for h in REGISTRY.hypotheses if h.hypothesis_id == self.hypothesis_id
                      and h.version == self.hypothesis_version), None)
        if match is None:
            raise ValueError("exact R3 hypothesis version is unavailable")
        return match

    @property
    def association_hypothesis_id(self) -> str:
        return _ASSOCIATION[self.hypothesis_id]

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_RELATIONSHIP_SPEC_V1", {
            "version": self.version, "registry": REGISTRY.fingerprint,
            "hypothesis": self.hypothesis.fingerprint,
            "association_hypothesis_id": self.association_hypothesis_id,
            "horizon": self.horizon.value, "target_kind": FeatureKind.VOLATILITY_SCALED_MOVE.value,
            "driver_kind": ("BASIS_POINT_CHANGE_DIVIDED_BY_100_TIMES_ROLLING_STD"
                            if self.hypothesis.driver_id in {"US02Y", "US10Y", "US10Y_REAL"}
                            else FeatureKind.VOLATILITY_SCALED_MOVE.value),
            "standardization_window": 5, "material_threshold": _decimal(self.material_threshold),
            "formula": "TARGET_MINUS_DRIVER_AND_SIGN_ADJUSTED_DISAGREEMENT_V1",
            "breakdown": "ADJACENT_VALID_R5_EXPECTED_SIGN_TO_NONEXPECTED_SIGN_V1",
        })


@dataclass(frozen=True, slots=True)
class RelationshipResult:
    specification: RelationshipSpec
    association: AssociationResult
    as_of: str
    state: RelationshipState
    observation_state: RelationshipState
    target_move: Feature | None
    driver_move: Feature | None
    driver_scale: Feature | None
    target_standardized: Decimal | None
    driver_standardized: Decimal | None
    relative_strength: Decimal | None
    disagreement: Decimal | None
    evidence_authority: EvidenceAuthority | None
    availability_precision: AvailabilityPrecision | None
    stale: bool
    prior_date: bool
    reason_codes: tuple[str, ...]

    @property
    def fingerprint(self) -> str:
        latest = self.association.latest
        return _hash("RAGNATELA_RELATIONSHIP_RESULT_V1", {
            "specification": self.specification.fingerprint,
            "hypothesis": self.specification.hypothesis.fingerprint,
            "association": self.association.fingerprint,
            "association_specification": self.association.specification.fingerprint,
            "as_of": self.as_of, "state": self.state.value,
            "observation_state": self.observation_state.value,
            "target_move": None if self.target_move is None else self.target_move.fingerprint,
            "driver_move": None if self.driver_move is None else self.driver_move.fingerprint,
            "driver_scale": None if self.driver_scale is None else self.driver_scale.fingerprint,
            "target_standardized": None if self.target_standardized is None else _decimal(self.target_standardized),
            "driver_standardized": None if self.driver_standardized is None else _decimal(self.driver_standardized),
            "relative_strength": None if self.relative_strength is None else _decimal(self.relative_strength),
            "disagreement": None if self.disagreement is None else _decimal(self.disagreement),
            "coverage": _decimal(latest.coverage), "association_status": latest.status.value,
            "paired_count": latest.paired_count, "requested_slots": latest.requested_slots,
            "evidence_authority": None if self.evidence_authority is None else self.evidence_authority.value,
            "availability_precision": None if self.availability_precision is None else self.availability_precision.value,
            "stale": self.stale, "prior_date": self.prior_date,
            "reason_codes": list(self.reason_codes),
        })


def _scaled_matches(feature: Feature | None, raw: Feature) -> bool:
    return (isinstance(feature, Feature) and feature.version == "R4_V1"
            and feature.kind is FeatureKind.VOLATILITY_SCALED_MOVE and feature.window == 5
            and feature.status is FeatureStatus.AVAILABLE and feature.value is not None
            and feature.unit == "RATIO" and feature.frequency is Frequency.M5
            and feature.instrument_id == raw.instrument_id and feature.as_of == raw.as_of
            and feature.source_event_times[-2:] == raw.source_event_times
            and feature.source_observation_fingerprints[-2:] == raw.source_observation_fingerprints
            and feature.source_snapshot_fingerprints[-2:] == raw.source_snapshot_fingerprints
            and feature.availability_precision is AvailabilityPrecision.CANDLE_CLOSE
            and feature.evidence_authority is not None
            and feature.evidence_authority is not EvidenceAuthority.UNKNOWN)


def _daily_target_matches(target: Feature | None, target_raw: Feature) -> bool:
    return (isinstance(target, Feature) and target.version == "R4_V1"
            and target.kind is FeatureKind.VOLATILITY_SCALED_MOVE and target.window == 5
            and target.status is FeatureStatus.AVAILABLE and target.unit == "RATIO"
            and target.frequency is Frequency.D1 and target.instrument_id == "XAUUSD"
            and target.as_of == target_raw.as_of and target.value is not None
            and target.source_event_times[-2:] == target_raw.source_event_times
            and target.source_observation_fingerprints[-2:] == target_raw.source_observation_fingerprints
            and target.source_snapshot_fingerprints[-2:] == target_raw.source_snapshot_fingerprints
            and target.evidence_authority is not None
            and target.evidence_authority is not EvidenceAuthority.UNKNOWN
            and target.availability_precision is AvailabilityPrecision.CANDLE_CLOSE)


def _daily_yield_matches(change: Feature | None, scale: Feature | None,
                         driver_raw: Feature) -> bool:
    return (isinstance(change, Feature) and change.fingerprint == driver_raw.fingerprint
            and change.status is FeatureStatus.STALE and change.value is not None
            and isinstance(scale, Feature) and scale.version == "R4_V1"
            and scale.kind is FeatureKind.ROLLING_STD and scale.window == 5
            and scale.unit == "PERCENT_PER_ANNUM" and scale.frequency is Frequency.D1
            and scale.instrument_id == change.instrument_id and scale.as_of == change.as_of
            and scale.status is FeatureStatus.STALE and scale.value is not None and scale.value > 0
            and scale.source_event_times[-2:] == change.source_event_times
            and scale.source_observation_fingerprints[-2:] == change.source_observation_fingerprints
            and scale.source_snapshot_fingerprints[-2:] == change.source_snapshot_fingerprints
            and scale.evidence_authority is not None
            and scale.evidence_authority is not EvidenceAuthority.UNKNOWN
            and change.availability_precision is AvailabilityPrecision.DATE_LEVEL
            and scale.availability_precision is AvailabilityPrecision.DATE_LEVEL)


def _daily_index_matches(scaled: Feature | None, driver_raw: Feature) -> bool:
    return (isinstance(scaled, Feature) and scaled.version == "R4_V1"
            and scaled.kind is FeatureKind.VOLATILITY_SCALED_MOVE and scaled.window == 5
            and scaled.status is FeatureStatus.STALE and scaled.value is not None
            and scaled.unit == "RATIO" and scaled.frequency is Frequency.D1
            and scaled.instrument_id == driver_raw.instrument_id
            and scaled.as_of == driver_raw.as_of
            and scaled.source_event_times[-2:] == driver_raw.source_event_times
            and scaled.source_observation_fingerprints[-2:] == driver_raw.source_observation_fingerprints
            and scaled.source_snapshot_fingerprints[-2:] == driver_raw.source_snapshot_fingerprints
            and scaled.evidence_authority is not None
            and scaled.evidence_authority is not EvidenceAuthority.UNKNOWN
            and scaled.availability_precision is AvailabilityPrecision.DATE_LEVEL)


def analyze_relationship(*, specification: RelationshipSpec, association: AssociationResult,
                         target_move: Feature | None = None,
                         driver_move: Feature | None = None,
                         driver_scale: Feature | None = None) -> RelationshipResult:
    """Describe latest paired movement and adjacent-window sign change; no forecast."""
    if not isinstance(specification, RelationshipSpec) or not isinstance(association, AssociationResult):
        raise ValueError("R6 specification and R5 result required")
    r5 = association.specification
    if (r5.hypothesis_id != specification.association_hypothesis_id
            or r5.horizon is not specification.horizon
            or r5.hypothesis_version != specification.hypothesis_version
            or r5.hypothesis.fingerprint != next(h.fingerprint for h in REGISTRY.hypotheses
                                                if h.hypothesis_id == r5.hypothesis_id
                                                and h.version == r5.hypothesis_version)
            or association.as_of != association.latest.as_of):
        raise ValueError("exact R3/R5 linkage or evaluation time mismatch")
    latest = association.latest
    pair = latest.pairs[-1] if latest.pairs and latest.pairs[-1].target.as_of == latest.as_of else None
    evidence = [latest.evidence_authority]
    precision = [latest.availability_precision]
    if pair is not None:
        evidence.append(pair.evidence_authority)
        precision.append(pair.availability_precision)
    for feature in (target_move, driver_move, driver_scale):
        if feature is not None:
            evidence.append(feature.evidence_authority)
            precision.append(feature.availability_precision)
    weakest_evidence = max((v for v in evidence if v is not None), key=_EVIDENCE_RANK.get, default=None)
    weakest_precision = max((v for v in precision if v is not None), key=_PRECISION_RANK.get, default=None)
    stale = (latest.stale_count > 0 or bool(pair and pair.stale)
             or any(f is not None and f.status is FeatureStatus.STALE
                    for f in (target_move, driver_move, driver_scale)))
    prior = (latest.prior_date_count > 0 or bool(pair and pair.prior_date)
             or any(f is not None and "PRIOR_DATE" in f.reason_codes
                    for f in (target_move, driver_move, driver_scale)))
    target_standardized = None
    driver_standardized = None

    def result(state: RelationshipState, observation: RelationshipState,
               strength: Decimal | None, disagreement: Decimal | None,
               reasons: tuple[str, ...]) -> RelationshipResult:
        return RelationshipResult(specification, association, latest.as_of, state, observation,
                                  target_move, driver_move, driver_scale,
                                  target_standardized, driver_standardized, strength, disagreement,
                                  weakest_evidence, weakest_precision, stale, prior, reasons)

    if latest.status is not AssociationStatus.AVAILABLE or latest.coverage != 1 or pair is None:
        return result(RelationshipState.UNDEFINED, RelationshipState.UNDEFINED, None, None,
                      ("ASSOCIATION_UNDEFINED_OR_CURRENT_PAIR_MISSING",))
    if specification.horizon is Horizon.INTRADAY:
        compatible = (driver_scale is None and _scaled_matches(target_move, pair.target)
                      and _scaled_matches(driver_move, pair.driver))
        driver_value = driver_move.value if compatible else None
        required_precision = AvailabilityPrecision.CANDLE_CLOSE
    else:
        target_valid = _daily_target_matches(target_move, pair.target)
        if specification.hypothesis.driver_id == "USD_INDEX_PROXY_FED_BROAD":
            compatible = (target_valid and driver_scale is None
                          and _daily_index_matches(driver_move, pair.driver))
            driver_value = driver_move.value if compatible else None
        else:
            compatible = (target_valid and _daily_yield_matches(driver_move, driver_scale,
                                                                pair.driver))
            if compatible:
                with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
                    driver_value = +(driver_move.value / (driver_scale.value * 100))
            else:
                driver_value = None
        required_precision = AvailabilityPrecision.DATE_LEVEL
    if not compatible:
        return result(RelationshipState.UNDEFINED, RelationshipState.UNDEFINED, None, None,
                      ("STANDARDIZED_FEATURE_UNAVAILABLE_OR_INCOMPATIBLE",))
    if weakest_evidence is EvidenceAuthority.UNKNOWN or weakest_precision is not required_precision:
        return result(RelationshipState.UNDEFINED, RelationshipState.UNDEFINED, None, None,
                      ("INSUFFICIENT_TEMPORAL_OR_EVIDENCE_AUTHORITY",))
    target, driver = target_move.value, driver_value
    target_standardized, driver_standardized = target, driver
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        strength = +(target - driver)
    sign = specification.hypothesis.expected_sign
    if sign not in (ExpectedSign.POSITIVE, ExpectedSign.NEGATIVE):
        return result(RelationshipState.UNDEFINED, RelationshipState.UNDEFINED, strength, None,
                      ("NO_FIXED_R3_EXPECTED_SIGN",))
    expected_target = driver if sign is ExpectedSign.POSITIVE else driver.copy_negate()
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        disagreement = +(target - expected_target)
    if driver.copy_abs() < specification.material_threshold:
        observation = RelationshipState.UNDEFINED
        reasons = ("NO_MATERIAL_DRIVER_MOVE",)
    elif target.copy_abs() >= specification.material_threshold and (target > 0) == (expected_target > 0):
        observation = RelationshipState.CONFIRMING
        reasons = ()
    elif target.copy_abs() >= specification.material_threshold and (target > 0) != (expected_target > 0):
        observation = RelationshipState.DIVERGENT
        reasons = ()
    else:
        observation = RelationshipState.NON_CONFIRMING
        reasons = ("TARGET_RESPONSE_SUBMATERIAL",)
    previous = association.windows[-2] if len(association.windows) > 1 else None
    expected_measured = MeasuredSign.POSITIVE if sign is ExpectedSign.POSITIVE else MeasuredSign.NEGATIVE
    breakdown = (previous is not None and previous.status is AssociationStatus.AVAILABLE
                 and previous.sign is expected_measured and latest.sign is not expected_measured)
    return result(RelationshipState.RELATIONSHIP_WEAKENING if breakdown else observation,
                  observation, strength, disagreement,
                  reasons + (("ADJACENT_R5_SIGN_CHANGE",) if breakdown else ()))
