"""Synthetic offline R6 state tests; no empirical Gold inference."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
import os
import subprocess
import sys

import pytest

from ragnatela.alignment import build_snapshot
from ragnatela.association import AssociationSpec, AssociationStatus, analyze_association
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, EvidenceAuthority, Frequency,
    PriorDateRule, Provenance, ScalarObservation, SnapshotPolicy,
)
from ragnatela.features import FeatureKind, FeatureStatus, calculate_feature
from ragnatela.hypotheses import Horizon
from ragnatela.relationship import RelationshipSpec, RelationshipState as State, analyze_relationship
from tests.test_ragnatela_r5 import _candle, _instrument, _levels


def _case(target_changes, driver_changes, *, mixed=False):
    assert len(target_changes) == len(driver_changes)
    xau, xag = _instrument("XAUUSD"), _instrument("XAGUSD")
    rows = {"XAUUSD": [], "XAGUSD": []}
    snapshots, targets, drivers = [], [], []
    target_scaled, driver_scaled = None, None
    start = datetime(2025, 1, 6, 12, tzinfo=timezone.utc)
    for index, (x, y) in enumerate(zip(_levels(target_changes), _levels(driver_changes))):
        at = start + timedelta(minutes=5 * index)
        rows["XAUUSD"].append(_candle(xau, at, x, Frequency.M5,
                                      EvidenceAuthority.POINT_IN_TIME_CERTIFIED if mixed else
                                      EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION))
        rows["XAGUSD"].append(_candle(xag, at, y, Frequency.M5,
                                      EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION))
        snapshots.append(build_snapshot(as_of=at, instruments=(xau, xag), observations=rows,
                                        policy=SnapshotPolicy(allow_historical_representation=True)))
        if index:
            history = tuple(snapshots)
            targets.append(calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
            drivers.append(calculate_feature(snapshots=history, instrument_id="XAGUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
            target_scaled = calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                              kind=FeatureKind.VOLATILITY_SCALED_MOVE, window=5)
            driver_scaled = calculate_feature(snapshots=history, instrument_id="XAGUSD",
                                              kind=FeatureKind.VOLATILITY_SCALED_MOVE, window=5)
    as_of = datetime.fromisoformat(targets[-1].as_of.replace("Z", "+00:00"))
    association = analyze_association(specification=AssociationSpec("XAG_CONFIRMATION", Horizon.INTRADAY),
                                      target_features=tuple(targets), driver_features=tuple(drivers), as_of=as_of)
    return association, target_scaled, driver_scaled


def _run(changes, driver, *, hypothesis="XAG_CONFIRMATION", mixed=False):
    association, target, source = _case(changes, driver, mixed=mixed)
    return analyze_relationship(specification=RelationshipSpec(hypothesis, Horizon.INTRADAY),
                                association=association, target_move=target, driver_move=source)


def test_confirmation_nonconfirmation_divergence_and_weak_disagreement():
    confirmed = _run((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    assert confirmed.state is State.CONFIRMING
    assert confirmed.relative_strength == 0
    assert confirmed.disagreement == 0
    assert confirmed.target_standardized == confirmed.driver_standardized
    nonconfirm = _run((1, 2, 1, 2, 1, 0.1), (1, 2, 1, 2, 1, 3))
    assert nonconfirm.observation_state is State.NON_CONFIRMING
    divergent = _run((1, 2, 1, 2, 1, -3), (1, 2, 1, 2, 1, 3))
    assert divergent.observation_state is State.DIVERGENT
    weak = _run((1, 2, 1, 2, 1, -0.1), (1, 2, 1, 2, 1, 3))
    assert weak.observation_state is State.NON_CONFIRMING
    assert weak.relative_strength < 0


def test_breakdown_is_separate_from_single_observation():
    result = _run((1, 2, 3, 4, 5, -8), (1, 2, 3, 4, 5, 8))
    assert result.association.windows[-2].status is AssociationStatus.AVAILABLE
    assert result.state is State.RELATIONSHIP_WEAKENING
    assert result.observation_state is State.DIVERGENT
    assert result.reason_codes[-1] == "ADJACENT_R5_SIGN_CHANGE"


def test_unspecified_and_regime_dependent_have_numeric_strength_without_scoring():
    for hypothesis in ("XAG_RELATIVE_STRENGTH", "XAG_DIVERGENCE"):
        result = _run((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3), hypothesis=hypothesis)
        assert result.state is State.UNDEFINED
        assert result.relative_strength == 0
        assert result.disagreement is None
        assert result.reason_codes == ("NO_FIXED_R3_EXPECTED_SIGN",)
        assert result.specification.hypothesis.fingerprint != result.association.specification.hypothesis.fingerprint


def test_coverage_missing_standardization_and_weakest_authority():
    association, target, driver = _case((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3), mixed=True)
    spec = RelationshipSpec("XAG_CONFIRMATION", Horizon.INTRADAY)
    result = analyze_relationship(specification=spec, association=association,
                                  target_move=target, driver_move=driver)
    assert result.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert result.availability_precision is AvailabilityPrecision.CANDLE_CLOSE
    assert not result.prior_date and not result.stale
    absent = analyze_relationship(specification=spec, association=association,
                                  target_move=target, driver_move=None)
    assert absent.state is State.UNDEFINED
    assert analyze_relationship(specification=spec, association=association,
                                target_move=replace(target, status=FeatureStatus.WARMUP, value=None),
                                driver_move=driver).state is State.UNDEFINED
    assert analyze_relationship(specification=spec, association=association,
                                target_move=replace(target, source_event_times=target.source_event_times[:-1]
                                                    + ("2025-01-06T00:00:00.000000Z",)),
                                driver_move=driver).state is State.UNDEFINED
    sparse = replace(association, windows=association.windows[:-1] +
                     (replace(association.latest, status=AssociationStatus.WARMUP,
                              coverage=Decimal("0.8")),))
    assert analyze_relationship(specification=spec, association=sparse,
                                target_move=target, driver_move=driver).state is State.UNDEFINED
    with pytest.raises(ValueError, match="linkage"):
        analyze_relationship(specification=RelationshipSpec("US10Y_REAL_OPPORTUNITY_COST", Horizon.DAILY),
                             association=association)


@pytest.mark.parametrize("driver_id,hypothesis", [
    ("US10Y_REAL", "US10Y_REAL_OPPORTUNITY_COST"),
    ("USD_INDEX_PROXY_FED_BROAD", "FED_BROAD_USD_INVERSE"),
    ("US02Y", "US02Y_POLICY"),
])
def test_daily_date_level_and_dxy_are_not_intraday_divergence(driver_id, hypothesis):
    xau, rate = _instrument("XAUUSD"), _instrument(driver_id)
    xau_days = (7, 8, 9, 10, 13, 14, 15)
    board_days = (6, 7, 8, 9, 10, 13, 14)
    xau_values = _levels((-1, -2, -1, -2, -1, -3))
    rate_values = (_levels((1, 2, 1, 2, 1, 3)) if driver_id == "USD_INDEX_PROXY_FED_BROAD"
                   else [Decimal("4"), Decimal("4.01"), Decimal("4.03"), Decimal("4.04"),
                         Decimal("4.06"), Decimal("4.07"), Decimal("4.10")])
    snapshots, targets, drivers, xau_rows, rate_rows = [], [], [], [], []
    for index, (day, board_day) in enumerate(zip(xau_days, board_days)):
        at = datetime(2025, 1, day, 12, tzinfo=timezone.utc)
        xau_rows.append(_candle(xau, at, xau_values[index], Frequency.D1,
                                EvidenceAuthority.POINT_IN_TIME_CERTIFIED))
        rate_rows.append(ScalarObservation(
            instrument=rate, event_time=date(2025, 1, board_day), available_at=None,
            frequency=Frequency.D1, unit=rate.unit,
            provenance=Provenance("TEST", driver_id, "synthetic", "b" * 64, at),
            version="V1", availability_authority=AvailabilityAuthority(
                AvailabilityPrecision.DATE_LEVEL, date(2025, 1, board_day)),
            evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
            value=rate_values[index]))
        snapshots.append(build_snapshot(
            as_of=at, instruments=(xau, rate),
            observations={"XAUUSD": tuple(xau_rows), driver_id: tuple(rate_rows)},
            policy=SnapshotPolicy(True, prior_date_rules=(PriorDateRule(driver_id, 3),))))
        if index:
            history = tuple(snapshots)
            targets.append(calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
            drivers.append(calculate_feature(
                snapshots=history, instrument_id=driver_id,
                kind=(FeatureKind.SIMPLE_RETURN if driver_id == "USD_INDEX_PROXY_FED_BROAD"
                      else FeatureKind.BASIS_POINT_CHANGE)))
    history = tuple(snapshots)
    target_scaled = calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                      kind=FeatureKind.VOLATILITY_SCALED_MOVE, window=5)
    driver_scale = calculate_feature(snapshots=history, instrument_id=driver_id,
                                     kind=(FeatureKind.VOLATILITY_SCALED_MOVE
                                           if driver_id == "USD_INDEX_PROXY_FED_BROAD"
                                           else FeatureKind.ROLLING_STD), window=5)
    association = analyze_association(
        specification=AssociationSpec(hypothesis, Horizon.DAILY),
        target_features=tuple(targets), driver_features=tuple(drivers),
        as_of=datetime.fromisoformat(targets[-1].as_of.replace("Z", "+00:00")))
    result = analyze_relationship(specification=RelationshipSpec(hypothesis, Horizon.DAILY),
                                  association=association, target_move=target_scaled,
                                  driver_move=(driver_scale if driver_id == "USD_INDEX_PROXY_FED_BROAD"
                                               else drivers[-1]),
                                  driver_scale=(None if driver_id == "USD_INDEX_PROXY_FED_BROAD" else driver_scale))
    if driver_id == "US02Y":
        assert result.state is State.UNDEFINED and result.relative_strength is not None
        assert result.disagreement is None
    else:
        assert result.state is State.CONFIRMING
        assert result.disagreement is not None
    assert result.prior_date and result.stale
    assert result.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert analyze_relationship(
        specification=RelationshipSpec(hypothesis, Horizon.DAILY),
        association=association).state is State.UNDEFINED
    with pytest.raises(ValueError):
        RelationshipSpec("US10Y_REAL_OPPORTUNITY_COST", Horizon.INTRADAY)
    with pytest.raises(ValueError):
        RelationshipSpec("DXY_INCREMENTAL", Horizon.INTRADAY)


def test_identity_and_fresh_process_determinism():
    result = _run((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    assert len(result.fingerprint) == 64
    assert result.fingerprint != _run((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3),
                                      hypothesis="XAG_RELATIVE_STRENGTH").fingerprint
    association, target, driver = _case((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    with localcontext() as context:
        context.prec = 12
        assert analyze_relationship(specification=RelationshipSpec("XAG_CONFIRMATION", Horizon.INTRADAY),
                                    association=association, target_move=target,
                                    driver_move=driver).fingerprint == result.fingerprint
    with pytest.raises(ValueError, match="one standardized"):
        RelationshipSpec("XAG_CONFIRMATION", Horizon.INTRADAY,
                         material_threshold=Decimal("0.5"))
    script = ("from tests.test_ragnatela_r6 import _run; "
              "print(_run((1,2,1,2,1,3),(1,2,1,2,1,3)).fingerprint)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-B", "-c", script]
    assert subprocess.check_output(command, env=env, text=True).strip() == result.fingerprint
    assert subprocess.check_output(command, env=env, text=True).strip() == result.fingerprint
