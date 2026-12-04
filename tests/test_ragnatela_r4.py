"""R4 measurements use synthetic R2 snapshots; no provider payload is read."""

from datetime import date, datetime, timedelta, timezone
from dataclasses import replace
from decimal import Decimal, localcontext
import os
import subprocess
import sys

import pytest

from ragnatela.alignment import build_snapshot
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, EvidenceAuthority, Frequency,
    Instrument, InstrumentKind, PriorDateRule, Provenance, ScalarObservation,
    SnapshotPolicy, TimedAgeRule,
)
from ragnatela.features import FeatureKind as K, FeatureStatus as S, allowed_feature_kinds, calculate_feature
from ragnatela.driver_registry import REGISTRY


UTC = timezone.utc
START = datetime(2025, 1, 6, 12, tzinfo=UTC)


def instrument(name="XAUUSD"):
    unit = ("PERCENT_PER_ANNUM" if name.startswith("US") and name != "USD_INDEX_PROXY_FED_BROAD"
            else "INDEX_JAN_2006_100" if name == "USD_INDEX_PROXY_FED_BROAD"
            else "USD_PER_TROY_OUNCE")
    return Instrument(name, "RATES" if unit == "PERCENT_PER_ANNUM" else "COMMODITY",
                      "TEST", unit, InstrumentKind.OBSERVED)


def timed_rows(values, name="XAUUSD", *, historical=False):
    inst = instrument(name)
    policy = SnapshotPolicy(
        allow_historical_representation=historical,
        timed_age_rules=(TimedAgeRule(name, Frequency.H1, timedelta(0), timedelta(hours=8)),))
    observations = []
    snapshots = []
    for index, value in enumerate(values):
        at = START + timedelta(hours=index)
        if value is not None:
            observations.append(ScalarObservation(
                instrument=inst, event_time=at, available_at=at, frequency=Frequency.H1,
                unit=inst.unit, provenance=Provenance("TEST", name, "synthetic", "a" * 64, at),
                version="V1", availability_authority=AvailabilityAuthority(AvailabilityPrecision.EXACT_TIMESTAMP),
                evidence_authority=(EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION if historical
                                    else EvidenceAuthority.POINT_IN_TIME_CERTIFIED), value=Decimal(str(value))))
        snapshots.append(build_snapshot(as_of=at, instruments=(inst,),
                                        observations={name: tuple(observations)}, policy=policy))
    return tuple(snapshots)


def calc(rows, kind, window=None, name="XAUUSD"):
    return calculate_feature(snapshots=rows, instrument_id=name, kind=kind, window=window)


def test_price_changes_and_domain():
    rows = timed_rows((100, 110))
    assert calc(rows, K.SIMPLE_RETURN).value == Decimal("0.1")
    with localcontext() as context:
        context.prec = 34
        assert calc(rows, K.LOG_RETURN).value == Decimal("1.1").ln()
    change = calc(rows, K.ABSOLUTE_CHANGE)
    assert (change.value, change.unit) == (Decimal(10), "USD_PER_TROY_OUNCE")
    assert calc(timed_rows((0, 100)), K.LOG_RETURN).status is S.INVALID_DOMAIN
    assert calc(timed_rows((0, 100)), K.ABSOLUTE_CHANGE).status is S.INVALID_DOMAIN
    assert calc(rows, K.BASIS_POINT_CHANGE).status is S.UNSUPPORTED
    assert calc(rows, K.SIMPLE_RETURN).fingerprint != calc(rows, K.LOG_RETURN).fingerprint


@pytest.mark.parametrize("name", ("US02Y", "US10Y", "US10Y_REAL"))
def test_yield_percent_points_to_basis_points(name):
    rows = timed_rows((4.25, 4.30), name)
    result = calc(rows, K.BASIS_POINT_CHANGE, name=name)
    assert (result.value, result.unit) == (Decimal("5.00"), "BASIS_POINTS")
    assert calc(rows, K.SIMPLE_RETURN, name=name).status is S.UNSUPPORTED
    assert calc(rows, K.ROLLING_MEAN, 2, name).value == Decimal("4.275")


def test_rolling_population_convention_and_causal_zscore():
    rows = timed_rows((10, 20, 30))
    assert calc(rows, K.ROLLING_MEAN, 3).value == Decimal(20)
    with localcontext() as context:
        context.prec = 34
        expected_std = (Decimal(200) / 3).sqrt()
        assert calc(rows, K.ROLLING_STD, 3).value == expected_std
        assert calc(rows, K.Z_SCORE, 3).value == Decimal(10) / expected_std
    assert calc(rows[:2], K.Z_SCORE, 3).status is S.WARMUP
    assert calc(rows, K.Z_SCORE, 2).fingerprint != calc(rows, K.Z_SCORE, 3).fingerprint
    assert calc(timed_rows((10, 10)), K.Z_SCORE, 2).status is S.UNDEFINED
    assert calc(timed_rows((10, 10)), K.ROLLING_STD, 2).value == 0


def test_volatility_is_unannualized_std_of_simple_returns():
    rows = timed_rows((100, 110, 99))
    assert calc(rows, K.ROLLING_VOLATILITY, 2).value == Decimal("0.1")
    assert calc(rows, K.VOLATILITY_SCALED_MOVE, 2).value == Decimal("-1")
    assert calc(rows[:2], K.ROLLING_VOLATILITY, 2).status is S.WARMUP
    assert calc(timed_rows((100, 100, 100)), K.VOLATILITY_SCALED_MOVE, 2).status is S.UNDEFINED


def test_missing_no_imputation_and_repeated_stale_not_counted():
    rows = timed_rows((100, None))
    assert calc(rows, K.SIMPLE_RETURN).status is S.WARMUP
    missing = timed_rows((100, None, None, None, None, None, None, None, None, None))
    assert calc(missing, K.SIMPLE_RETURN).status is S.MISSING
    assert calc(missing, K.SIMPLE_RETURN).value is None
    assert calc(timed_rows((100, None, 110)), K.SIMPLE_RETURN).value == Decimal("0.1")


def test_stale_weak_authority_and_fingerprints():
    rows = timed_rows((100, 110, None), historical=True)
    feature = calc(rows, K.SIMPLE_RETURN)
    assert feature.status is S.STALE
    assert feature.reason_codes == ("AGE_EXCEEDED",)
    assert feature.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert feature.availability_precision is AvailabilityPrecision.EXACT_TIMESTAMP
    assert len(feature.source_observation_fingerprints) == 2
    assert feature.fingerprint == calc(rows, K.SIMPLE_RETURN).fingerprint


def test_weakest_evidence_when_sources_differ():
    base = timed_rows((100, 110))
    inst = base[0].items[0].instrument
    first = replace(base[0].items[0].observation,
                    evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION)
    policy = replace(base[0].policy, allow_historical_representation=True)
    older = build_snapshot(as_of=base[0].as_of, instruments=(inst,),
                           observations={inst.canonical_id: (first,)}, policy=policy)
    newer = build_snapshot(as_of=base[1].as_of, instruments=(inst,),
                           observations={inst.canonical_id: (first, base[1].items[0].observation)},
                           policy=policy)
    feature = calc((older, newer), K.SIMPLE_RETURN)
    assert feature.status is S.AVAILABLE
    assert feature.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert first.fingerprint in feature.source_observation_fingerprints


def test_date_level_never_becomes_intraday():
    name = "US10Y"
    inst = instrument(name)
    policy = SnapshotPolicy(True, prior_date_rules=(PriorDateRule(name, 3),))
    observations = []
    snapshots = []
    for index, value in enumerate(("4.1", "4.2")):
        day = date(2025, 1, 6 + index)
        observations.append(ScalarObservation(
            instrument=inst, event_time=day, available_at=None, frequency=Frequency.D1,
            unit=inst.unit, provenance=Provenance("TEST", name, "synthetic", "b" * 64, START),
            version="V1", availability_authority=AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, day),
            evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
            value=Decimal(value)))
        snapshots.append(build_snapshot(as_of=datetime(2025, 1, 7 + index, 12, tzinfo=UTC),
                                        instruments=(inst,), observations={name: tuple(observations[:index + 1])},
                                        policy=policy))
    feature = calc(tuple(snapshots), K.BASIS_POINT_CHANGE, name=name)
    assert (feature.value, feature.status) == (Decimal(10), S.STALE)
    assert feature.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert feature.source_event_times == ("2025-01-06", "2025-01-07")


def test_snapshot_policy_and_future_snapshot_rejected():
    rows = timed_rows((100, 110))
    with pytest.raises(ValueError, match="increasing"):
        calc(tuple(reversed(rows)), K.SIMPLE_RETURN)
    with pytest.raises(ValueError, match="window"):
        calc(rows, K.Z_SCORE, 1)
    fake = replace(rows[-1], as_of=rows[-1].as_of + timedelta(days=1),
                   items=(replace(rows[-1].items[0], status=rows[0].items[0].status),))
    with pytest.raises(ValueError, match="R2 eligibility"):
        calc((rows[0], fake), K.SIMPLE_RETURN)


def test_r3_definition_linkage_is_measurement_only():
    core = {driver.driver_id for driver in REGISTRY.drivers if driver.driver_id in {
        "XAGUSD", "US02Y", "US10Y", "US10Y_REAL", "USD_INDEX_PROXY_FED_BROAD"}}
    assert len(core) == 5
    assert all(allowed_feature_kinds(name) for name in core)
    assert K.BASIS_POINT_CHANGE in allowed_feature_kinds("US10Y_REAL")
    assert K.SIMPLE_RETURN in allowed_feature_kinds("XAUUSD")
    assert not allowed_feature_kinds("DXY")
    assert not allowed_feature_kinds("GSR")


def test_fresh_process_offline_determinism():
    script = ("from tests.test_ragnatela_r4 import timed_rows,calc,K; "
              "print(calc(timed_rows((100,110)),K.SIMPLE_RETURN).fingerprint)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    commands = [sys.executable, "-B", "-c", script]
    first = subprocess.check_output(commands, env=env, text=True).strip()
    second = subprocess.check_output(commands, env=env, text=True).strip()
    assert first == second == calc(timed_rows((100, 110)), K.SIMPLE_RETURN).fingerprint
