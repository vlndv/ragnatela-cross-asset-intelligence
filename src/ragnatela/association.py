"""R5 descriptive, point-in-time association of R4 features.

No provider access, significance test, forecast, or trading decision lives here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum
from hashlib import sha256

from ragnatela.canonical import canonical_json_bytes
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, Frequency, _decimal, _time
from ragnatela.driver_registry import REGISTRY
from ragnatela.features import Feature, FeatureKind, FeatureStatus
from ragnatela.hypotheses import ExpectedSign, Feasibility, Horizon


_VERSION = "R5_V1"
_WINDOW = 5  # predeclared target evaluation slots, including missing slots
_TOLERANCE = Decimal("1e-24")
_PRECISION_RANK = {AvailabilityPrecision.EXACT_TIMESTAMP: 0,
                   AvailabilityPrecision.CANDLE_CLOSE: 1,
                   AvailabilityPrecision.DATE_LEVEL: 2,
                   AvailabilityPrecision.UNKNOWN: 3}
_EVIDENCE_RANK = {EvidenceAuthority.POINT_IN_TIME_CERTIFIED: 0,
                  EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION: 1,
                  EvidenceAuthority.UNKNOWN: 2}
# These are descriptive slices of R3 questions, not complete tests of their
# incremental, conditional, future-outcome, or promotion criteria.
_SUPPORTED = {
    "XAG_CONFIRMATION": ("XAGUSD", Horizon.INTRADAY, FeatureKind.SIMPLE_RETURN, "SAME_M5_INTERVAL"),
    "US02Y_POLICY": ("US02Y", Horizon.DAILY, FeatureKind.BASIS_POINT_CHANGE, "PRIOR_DATE_DAILY"),
    "US10Y_NOMINAL": ("US10Y", Horizon.DAILY, FeatureKind.BASIS_POINT_CHANGE, "PRIOR_DATE_DAILY"),
    "US10Y_REAL_OPPORTUNITY_COST": ("US10Y_REAL", Horizon.DAILY,
                                   FeatureKind.BASIS_POINT_CHANGE, "PRIOR_DATE_DAILY"),
    "FED_BROAD_USD_INVERSE": ("USD_INDEX_PROXY_FED_BROAD", Horizon.DAILY,
                              FeatureKind.SIMPLE_RETURN, "PRIOR_DATE_DAILY"),
}


def _hash(domain: str, payload: dict) -> str:
    return sha256(canonical_json_bytes({"domain": domain, "payload": payload})).hexdigest()


def _instant(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("feature as_of must be an ISO UTC instant") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("feature as_of must be UTC")
    return parsed.astimezone(timezone.utc)


class AssociationStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    WARMUP = "WARMUP"
    UNDEFINED = "UNDEFINED"


class MeasuredSign(str, Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    ZERO = "ZERO"


@dataclass(frozen=True, slots=True)
class AssociationSpec:
    hypothesis_id: str
    horizon: Horizon
    window: int = _WINDOW
    version: str = _VERSION
    hypothesis_version: str = "1.0.0"

    def __post_init__(self) -> None:
        if self.version != _VERSION or type(self.window) is not int or self.window != _WINDOW:
            raise ValueError("R5 V1 uses the predeclared five-slot Pearson window")
        definition = _SUPPORTED.get(self.hypothesis_id)
        if definition is None or self.horizon is not definition[1]:
            raise ValueError("R3 hypothesis/horizon has no R5 descriptive slice")
        hypothesis = self.hypothesis
        plan = next(p for p in hypothesis.horizons if p.horizon is self.horizon)
        if plan.feasibility is not Feasibility.R1_R2_RESEARCH_ONLY:
            raise ValueError("R3 horizon is not feasible")

    @property
    def hypothesis(self):
        match = next((h for h in REGISTRY.hypotheses
                      if h.hypothesis_id == self.hypothesis_id and h.version == self.hypothesis_version), None)
        if match is None:
            raise ValueError("exact R3 hypothesis version is unavailable")
        return match

    @property
    def driver_id(self) -> str:
        return _SUPPORTED[self.hypothesis_id][0]

    @property
    def driver_kind(self) -> FeatureKind:
        return _SUPPORTED[self.hypothesis_id][2]

    @property
    def pairing(self) -> str:
        return _SUPPORTED[self.hypothesis_id][3]

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_ASSOCIATION_SPEC_V1", {
            "version": self.version, "registry_fingerprint": REGISTRY.fingerprint,
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_version": self.hypothesis.version,
            "hypothesis_fingerprint": self.hypothesis.fingerprint,
            "target_id": "XAUUSD", "target_kind": FeatureKind.SIMPLE_RETURN.value,
            "driver_id": self.driver_id, "driver_kind": self.driver_kind.value,
            "feature_version": "R4_V1", "horizon": self.horizon.value,
            "method": "PEARSON", "window": self.window,
            "window_unit": "TARGET_EVALUATION_SLOTS", "pairing": self.pairing,
        })


@dataclass(frozen=True, slots=True)
class AssociationPair:
    target: Feature
    driver: Feature
    evidence_authority: EvidenceAuthority
    availability_precision: AvailabilityPrecision
    stale: bool
    prior_date: bool

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_ASSOCIATION_PAIR_V1", {
            "target": self.target.fingerprint, "driver": self.driver.fingerprint,
            "target_event_times": list(self.target.source_event_times),
            "driver_event_times": list(self.driver.source_event_times),
            "target_sources": list(self.target.source_observation_fingerprints),
            "driver_sources": list(self.driver.source_observation_fingerprints),
            "target_snapshots": list(self.target.source_snapshot_fingerprints),
            "driver_snapshots": list(self.driver.source_snapshot_fingerprints),
            "evidence_authority": self.evidence_authority.value,
            "availability_precision": self.availability_precision.value,
            "stale": self.stale, "prior_date": self.prior_date,
        })


@dataclass(frozen=True, slots=True)
class AssociationWindow:
    as_of: str
    status: AssociationStatus
    coefficient: Decimal | None
    sign: MeasuredSign | None
    requested_slots: int
    paired_count: int
    excluded_count: int
    coverage: Decimal
    pairs: tuple[AssociationPair, ...]
    exclusions: tuple[tuple[str, str], ...]
    evidence_authority: EvidenceAuthority | None
    availability_precision: AvailabilityPrecision | None
    stale_count: int
    prior_date_count: int
    reason_codes: tuple[str, ...]

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_ASSOCIATION_WINDOW_V1", {
            "as_of": self.as_of, "status": self.status.value,
            "coefficient": None if self.coefficient is None else _decimal(self.coefficient),
            "sign": None if self.sign is None else self.sign.value,
            "requested_slots": self.requested_slots, "paired_count": self.paired_count,
            "excluded_count": self.excluded_count, "coverage": _decimal(self.coverage),
            "pairs": [p.fingerprint for p in self.pairs],
            "exclusions": [list(x) for x in self.exclusions],
            "evidence_authority": None if self.evidence_authority is None else self.evidence_authority.value,
            "availability_precision": None if self.availability_precision is None else self.availability_precision.value,
            "stale_count": self.stale_count, "prior_date_count": self.prior_date_count,
            "reason_codes": list(self.reason_codes),
        })


@dataclass(frozen=True, slots=True)
class AssociationResult:
    specification: AssociationSpec
    as_of: str
    windows: tuple[AssociationWindow, ...]
    valid_window_count: int
    sign_persistence: Decimal | None
    coefficient_dispersion: Decimal | None
    expected_sign_fraction: Decimal | None

    @property
    def latest(self) -> AssociationWindow:
        return self.windows[-1]

    @property
    def fingerprint(self) -> str:
        return _hash("RAGNATELA_ASSOCIATION_RESULT_V1", {
            "specification": self.specification.fingerprint, "as_of": self.as_of,
            "windows": [w.fingerprint for w in self.windows],
            "valid_window_count": self.valid_window_count,
            "sign_persistence": None if self.sign_persistence is None else _decimal(self.sign_persistence),
            "coefficient_dispersion": None if self.coefficient_dispersion is None else _decimal(self.coefficient_dispersion),
            "expected_sign_fraction": None if self.expected_sign_fraction is None else _decimal(self.expected_sign_fraction),
        })


def _pearson(pairs: tuple[AssociationPair, ...]) -> Decimal | None:
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        n = Decimal(len(pairs))
        target_mean = sum(p.target.value for p in pairs) / n
        driver_mean = sum(p.driver.value for p in pairs) / n
        target_deltas = [p.target.value - target_mean for p in pairs]
        driver_deltas = [p.driver.value - driver_mean for p in pairs]
        target_sum = sum(x * x for x in target_deltas)
        driver_sum = sum(x * x for x in driver_deltas)
        if target_sum == 0 or driver_sum == 0:
            return None
        value = sum(x * y for x, y in zip(target_deltas, driver_deltas)) / (target_sum * driver_sum).sqrt()
        if abs(value) > 1 + _TOLERANCE:
            raise ArithmeticError("Pearson coefficient outside numerical tolerance")
        # Correct only sub-tolerance Decimal rounding above the mathematical bound.
        return +max(Decimal(-1), min(Decimal(1), value))


def _indexed(features: tuple[Feature, ...], instrument_id: str, kind: FeatureKind,
             cutoff: datetime) -> dict[datetime, Feature]:
    if not isinstance(features, tuple):
        raise ValueError("R4 feature tuple required")
    result = {}
    for feature in features:
        if (not isinstance(feature, Feature) or feature.instrument_id != instrument_id
                or feature.kind is not kind or feature.version != "R4_V1" or feature.window is not None):
            raise ValueError("feature definition does not match association specification")
        at = _instant(feature.as_of)
        if at > cutoff:
            continue
        old = result.get(at)
        if old is not None and old.fingerprint != feature.fingerprint:
            raise ValueError("conflicting R4 features at one evaluation time")
        result[at] = feature
    return result


def _pair(spec: AssociationSpec, target: Feature, driver: Feature | None) -> tuple[AssociationPair | None, str]:
    if driver is None:
        return None, "NO_DRIVER_FEATURE"
    if target.status is not FeatureStatus.AVAILABLE or driver.status not in (FeatureStatus.AVAILABLE, FeatureStatus.STALE):
        return None, "UNDEFINED_OR_MISSING_FEATURE"
    if (target.value is None or driver.value is None or not target.source_event_times
            or not driver.source_event_times or target.evidence_authority is None
            or driver.evidence_authority is None or target.availability_precision is None
            or driver.availability_precision is None):
        return None, "INCOMPLETE_PROVENANCE"
    if (target.evidence_authority is EvidenceAuthority.UNKNOWN
            or driver.evidence_authority is EvidenceAuthority.UNKNOWN):
        return None, "UNQUALIFIED_EVIDENCE"
    plan = next(p for p in spec.hypothesis.horizons if p.horizon is spec.horizon)
    if (_EVIDENCE_RANK[target.evidence_authority] > _EVIDENCE_RANK[plan.minimum_evidence]
            or _EVIDENCE_RANK[driver.evidence_authority] > _EVIDENCE_RANK[plan.minimum_evidence]
            or _PRECISION_RANK[target.availability_precision] > _PRECISION_RANK[plan.minimum_precision]
            or _PRECISION_RANK[driver.availability_precision] > _PRECISION_RANK[plan.minimum_precision]):
        return None, "BELOW_HYPOTHESIS_AUTHORITY"
    at = _instant(target.as_of)
    if spec.pairing == "SAME_M5_INTERVAL":
        if (target.frequency is not Frequency.M5 or driver.frequency is not Frequency.M5
                or target.status is not FeatureStatus.AVAILABLE or driver.status is not FeatureStatus.AVAILABLE
                or target.availability_precision is not AvailabilityPrecision.CANDLE_CLOSE
                or driver.availability_precision is not AvailabilityPrecision.CANDLE_CLOSE
                or len(target.source_event_times) != 2
                or target.source_event_times != driver.source_event_times
                or target.source_event_times[-1] != _time(at)
                or _instant(target.source_event_times[-1]) - _instant(target.source_event_times[-2])
                   != timedelta(minutes=5)):
            return None, "M5_INTERVAL_MISMATCH"
    else:
        if (target.frequency is not Frequency.D1 or driver.frequency is not Frequency.D1
                or target.availability_precision is not AvailabilityPrecision.CANDLE_CLOSE
                or driver.availability_precision is not AvailabilityPrecision.DATE_LEVEL
                or driver.status is not FeatureStatus.STALE or "PRIOR_DATE" not in driver.reason_codes
                or len(target.source_event_times) != 2
                or target.source_event_times[-1] != _time(at)
                or driver.source_event_times[-1] != target.source_event_times[-2][:10]
                or driver.source_event_times[-1] >= at.date().isoformat()):
            return None, "PRIOR_DATE_ALIGNMENT_MISMATCH"
    evidence = max((target.evidence_authority, driver.evidence_authority), key=_EVIDENCE_RANK.get)
    precision = max((target.availability_precision, driver.availability_precision), key=_PRECISION_RANK.get)
    prior = spec.pairing == "PRIOR_DATE_DAILY"
    return AssociationPair(target, driver, evidence, precision,
                           target.status is FeatureStatus.STALE or driver.status is FeatureStatus.STALE,
                           prior), ""


def analyze_association(*, specification: AssociationSpec, target_features: tuple[Feature, ...],
                        driver_features: tuple[Feature, ...], as_of: datetime) -> AssociationResult:
    """Compute causal five-slot Pearson windows through as_of; never skip a missing slot."""
    if not isinstance(specification, AssociationSpec) or not isinstance(as_of, datetime) or as_of.tzinfo is None:
        raise ValueError("specification and aware as_of required")
    cutoff = as_of.astimezone(timezone.utc)
    targets = _indexed(target_features, "XAUUSD", FeatureKind.SIMPLE_RETURN, cutoff)
    drivers = _indexed(driver_features, specification.driver_id, specification.driver_kind, cutoff)
    slots = sorted(targets)
    if not slots:
        raise ValueError("at least one target evaluation slot required")
    windows = []
    for index, at in enumerate(slots):
        selected = slots[max(0, index - specification.window + 1):index + 1]
        pairs = []
        exclusions = []
        used_driver_events = set()
        for slot in selected:
            pair, reason = _pair(specification, targets[slot], drivers.get(slot))
            if pair is not None:
                event = pair.driver.source_event_times[-1]
                if event in used_driver_events:
                    reason = "REPEATED_DRIVER_OBSERVATION"
                else:
                    used_driver_events.add(event)
                    pairs.append(pair)
                    continue
            exclusions.append((_time(slot), reason))
        selected_pairs = tuple(pairs)
        coefficient = _pearson(selected_pairs) if len(selected) == specification.window and len(pairs) == specification.window else None
        status = (AssociationStatus.WARMUP if len(selected) < specification.window or len(pairs) < specification.window
                  else AssociationStatus.UNDEFINED if coefficient is None else AssociationStatus.AVAILABLE)
        sign = (None if coefficient is None else MeasuredSign.POSITIVE if coefficient > 0
                else MeasuredSign.NEGATIVE if coefficient < 0 else MeasuredSign.ZERO)
        with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
            coverage = Decimal(len(pairs)) / Decimal(len(selected))
        reason_codes = (("INSUFFICIENT_SLOTS",) if len(selected) < specification.window else
                        ("EXCLUDED_PAIRS",) if len(pairs) < specification.window else
                        ("ZERO_VARIANCE",) if coefficient is None else ())
        windows.append(AssociationWindow(
            _time(at), status, coefficient, sign, len(selected), len(pairs), len(exclusions),
            coverage, selected_pairs, tuple(exclusions),
            max((p.evidence_authority for p in pairs), key=_EVIDENCE_RANK.get) if pairs else None,
            max((p.availability_precision for p in pairs), key=_PRECISION_RANK.get) if pairs else None,
            sum(p.stale for p in pairs), sum(p.prior_date for p in pairs), reason_codes))
    valid = [w for w in windows if w.status is AssociationStatus.AVAILABLE]
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        sign_transitions = [(left, right) for left, right in zip(windows, windows[1:])
                            if left.status is AssociationStatus.AVAILABLE
                            and right.status is AssociationStatus.AVAILABLE
                            and left.sign is not MeasuredSign.ZERO
                            and right.sign is not MeasuredSign.ZERO]
        persistence = (None if not sign_transitions else
                       Decimal(sum(left.sign is right.sign for left, right in sign_transitions)) /
                       Decimal(len(sign_transitions)))
        if valid:
            mean = sum(w.coefficient for w in valid) / Decimal(len(valid))
            dispersion = +(sum((w.coefficient - mean) ** 2 for w in valid) / Decimal(len(valid))).sqrt()
        else:
            dispersion = None
        expected = specification.hypothesis.expected_sign
        expected_fraction = (Decimal(sum(w.sign.value == expected.value for w in valid)) / Decimal(len(valid))
                             if valid and expected in (ExpectedSign.POSITIVE, ExpectedSign.NEGATIVE) else None)
    return AssociationResult(specification, _time(cutoff), tuple(windows), len(valid),
                             persistence, dispersion, expected_fraction)
