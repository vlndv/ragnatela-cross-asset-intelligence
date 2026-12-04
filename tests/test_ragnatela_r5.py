"""R5 synthetic/offline association tests; coefficients are not Gold findings."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
import subprocess
import sys

import pytest

from ragnatela.alignment import build_snapshot
from ragnatela.association import (
    AssociationSpec, AssociationStatus, MeasuredSign, analyze_association,
)
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, CandleObservation, EvidenceAuthority,
    Frequency, Instrument, InstrumentKind, PriorDateRule, Provenance, ScalarObservation,
    SnapshotPolicy,
)
from ragnatela.features import FeatureKind, calculate_feature
from ragnatela.hypotheses import Horizon


UTC = timezone.utc
START = datetime(2025, 1, 6, 12, tzinfo=UTC)


def _instrument(name):
    unit = ("PERCENT_PER_ANNUM" if name in {"US02Y", "US10Y", "US10Y_REAL"}
            else "INDEX_JAN_2006_100" if name == "USD_INDEX_PROXY_FED_BROAD"
            else "USD_PER_TROY_OUNCE")
    return Instrument(name, "TEST", "TEST", unit, InstrumentKind.OBSERVED)


def _levels(returns):
    values = [Decimal(100)]
    for change in returns:
        values.append(values[-1] * (1 + Decimal(str(change)) / 100))
    return values


def _candle(inst, at, value, frequency, evidence):
    value = Decimal(str(value))
    return CandleObservation(
        instrument=inst, event_time=at, available_at=at, frequency=frequency,
        unit=inst.unit, provenance=Provenance("TEST", inst.canonical_id, "synthetic",
                                             "a" * 64, at), version="V1",
        availability_authority=AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE),
        evidence_authority=evidence, start_time=at - (timedelta(minutes=5) if frequency is Frequency.M5
                                                      else timedelta(days=1)),
        open=value, high=value, low=value, close=value)


def metal_features(target_returns, driver_returns, *, mixed=False, missing_index=None):
    assert len(target_returns) == len(driver_returns)
    xau, xag = _instrument("XAUUSD"), _instrument("XAGUSD")
    target_levels, driver_levels = _levels(target_returns), _levels(driver_returns)
    rows = {"XAUUSD": [], "XAGUSD": []}
    snapshots = []
    targets, drivers = [], []
    policy = SnapshotPolicy(allow_historical_representation=True)
    for index, (x, y) in enumerate(zip(target_levels, driver_levels)):
        at = START + timedelta(minutes=5 * index)
        if index != missing_index:
            rows["XAUUSD"].append(_candle(xau, at, x, Frequency.M5,
                                          EvidenceAuthority.POINT_IN_TIME_CERTIFIED if mixed
                                          else EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION))
            rows["XAGUSD"].append(_candle(xag, at, y, Frequency.M5,
                                          EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION))
        snapshots.append(build_snapshot(
            as_of=at, instruments=(xau, xag), observations=rows, policy=policy))
        if index:
            history = tuple(snapshots)
            targets.append(calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
            drivers.append(calculate_feature(snapshots=history, instrument_id="XAGUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
    return tuple(targets), tuple(drivers)


def daily_features(driver_id="US10Y_REAL"):
    xau, driver = _instrument("XAUUSD"), _instrument(driver_id)
    dates = [date(2025, 1, day) for day in (7, 8, 9, 10, 13, 14, 15)]
    board_dates = [date(2025, 1, day) for day in (6, 7, 8, 9, 10, 13, 14)]
    values = _levels((1, 2, 3, 4, 5, 6))
    policy = SnapshotPolicy(True, prior_date_rules=(PriorDateRule(driver_id, 3),))
    xau_rows, driver_rows, snapshots, targets, drivers = [], [], [], [], []
    for index, (day, board_day, xau_value) in enumerate(zip(dates, board_dates, values)):
        at = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
        xau_rows.append(_candle(xau, at, xau_value, Frequency.D1,
                                EvidenceAuthority.POINT_IN_TIME_CERTIFIED))
        driver_rows.append(ScalarObservation(
            instrument=driver, event_time=board_day, available_at=None,
            frequency=Frequency.D1, unit=driver.unit,
            provenance=Provenance("TEST", driver_id, "synthetic", "b" * 64, START),
            version="V1", availability_authority=AvailabilityAuthority(
                AvailabilityPrecision.DATE_LEVEL, board_day),
            evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
            value=Decimal("4") + Decimal(index * index) / 100))
        snapshots.append(build_snapshot(as_of=at, instruments=(xau, driver),
                                        observations={"XAUUSD": tuple(xau_rows),
                                                      driver_id: tuple(driver_rows)}, policy=policy))
        if index:
            history = tuple(snapshots)
            targets.append(calculate_feature(snapshots=history, instrument_id="XAUUSD",
                                             kind=FeatureKind.SIMPLE_RETURN))
            drivers.append(calculate_feature(
                snapshots=history, instrument_id=driver_id,
                kind=(FeatureKind.SIMPLE_RETURN if driver_id == "USD_INDEX_PROXY_FED_BROAD"
                      else FeatureKind.BASIS_POINT_CHANGE)))
    return tuple(targets), tuple(drivers)


def _run(targets, drivers, hypothesis="XAG_CONFIRMATION", horizon=Horizon.INTRADAY, cutoff=None):
    return analyze_association(
        specification=AssociationSpec(hypothesis, horizon), target_features=targets,
        driver_features=drivers, as_of=cutoff or datetime.fromisoformat(targets[-1].as_of.replace("Z", "+00:00")))


def test_semantic_time_pairing_order_and_conflict():
    targets, drivers = metal_features((1, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 6))
    result = _run(targets, drivers)
    assert result.latest.status is AssociationStatus.AVAILABLE
    assert result.latest.coefficient == 1
    cutoff = datetime.fromisoformat(targets[-1].as_of.replace("Z", "+00:00"))
    assert result.fingerprint == _run(tuple(reversed(targets)), tuple(reversed(drivers)), cutoff=cutoff).fingerprint
    assert all(p.target.source_event_times == p.driver.source_event_times for p in result.latest.pairs)
    with pytest.raises(ValueError, match="conflicting"):
        _run(targets, drivers + (replace(drivers[0], value=Decimal("0.9")),))
    shifted = (replace(drivers[0], as_of=targets[1].as_of),) + drivers[1:]
    with pytest.raises(ValueError, match="conflicting"):
        _run(targets, shifted)
    wrong_interval = (replace(drivers[0], source_event_times=("2025-01-06T11:50:00.000000Z",
                                                               drivers[0].source_event_times[-1])),) + drivers[1:]
    rejected = _run(targets, wrong_interval)
    assert rejected.windows[0].exclusions[0][1] == "M5_INTERVAL_MISMATCH"
    gap_targets, gap_drivers = metal_features((1, 2, 3, 4, 5, 6),
                                             (1, 2, 3, 4, 5, 6), missing_index=3)
    gap_result = _run(gap_targets, gap_drivers)
    assert any(reason == "M5_INTERVAL_MISMATCH" for _, reason in gap_result.latest.exclusions)


@pytest.mark.parametrize("driver_returns,sign", [
    ((1, 2, 3, 4, 5, 6), MeasuredSign.POSITIVE),
    ((-1, -2, -3, -4, -5, -6), MeasuredSign.NEGATIVE),
    ((0, 1, 1, -1, -1, 0), MeasuredSign.ZERO),
])
def test_pearson_positive_negative_near_zero(driver_returns, sign):
    target_returns = (1, 2, 3, 4, 5, 6) if sign is not MeasuredSign.ZERO else (0, 1, -1, 1, -1, 0)
    targets, drivers = metal_features(target_returns, driver_returns)
    result = _run(targets, drivers)
    assert result.latest.status is AssociationStatus.AVAILABLE
    assert result.latest.sign is sign or (sign is MeasuredSign.ZERO and abs(result.latest.coefficient) < Decimal("1e-25"))
    assert abs(result.latest.coefficient) <= 1
    assert result.latest.coverage == 1


def test_constant_warmup_missing_coverage_and_no_future():
    targets, drivers = metal_features((1, 1, 1, 1, 1, 1, 1), (1, 2, 3, 4, 5, 6, 7))
    constant = _run(targets, drivers)
    assert constant.latest.status is AssociationStatus.UNDEFINED
    assert constant.latest.coefficient is None
    assert constant.latest.reason_codes == ("ZERO_VARIANCE",)
    assert constant.windows[0].status is AssociationStatus.WARMUP
    missing = _run(targets, drivers[:2] + drivers[3:])
    assert missing.latest.status is AssociationStatus.WARMUP
    assert missing.latest.paired_count == 4
    assert missing.latest.excluded_count == 1
    assert missing.latest.coverage == Decimal("0.8")
    assert missing.latest.exclusions[0][1] == "NO_DRIVER_FEATURE"
    early = _run(targets, drivers, cutoff=datetime.fromisoformat(targets[4].as_of.replace("Z", "+00:00")))
    assert early.fingerprint == _run(targets[:5], drivers[:5]).fingerprint


def test_rolling_sign_change_stability_and_weakest_evidence():
    target_returns = tuple(range(1, 15))
    driver_returns = tuple(range(1, 8)) + tuple(-n for n in range(8, 15))
    targets, drivers = metal_features(target_returns, driver_returns, mixed=True)
    result = _run(targets, drivers)
    signs = [w.sign for w in result.windows if w.status is AssociationStatus.AVAILABLE]
    assert MeasuredSign.POSITIVE in signs and MeasuredSign.NEGATIVE in signs
    assert result.sign_persistence is not None and result.sign_persistence < 1
    assert result.coefficient_dispersion > 0
    assert result.expected_sign_fraction < 1
    assert result.latest.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert result.latest.availability_precision is AvailabilityPrecision.CANDLE_CLOSE


def test_sign_persistence_does_not_bridge_missing_windows():
    changes = tuple(range(1, 12))
    targets, drivers = metal_features(changes, changes)
    result = _run(targets, drivers[:5] + drivers[6:])
    assert result.valid_window_count == 2
    assert result.sign_persistence is None


@pytest.mark.parametrize("hypothesis,driver", [
    ("US02Y_POLICY", "US02Y"), ("US10Y_NOMINAL", "US10Y"),
    ("US10Y_REAL_OPPORTUNITY_COST", "US10Y_REAL"),
    ("FED_BROAD_USD_INVERSE", "USD_INDEX_PROXY_FED_BROAD"),
])
def test_prior_date_daily_slices_no_intraday_fabrication(hypothesis, driver):
    targets, drivers = daily_features(driver)
    result = _run(targets, drivers, hypothesis, Horizon.DAILY)
    assert result.latest.status is AssociationStatus.AVAILABLE
    assert result.latest.paired_count == 5
    assert result.latest.stale_count == result.latest.prior_date_count == 5
    assert result.latest.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert result.latest.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert all(p.driver.source_event_times[-1] == p.target.source_event_times[-2][:10]
               for p in result.latest.pairs)
    if hypothesis in {"US02Y_POLICY", "US10Y_NOMINAL"}:
        assert result.expected_sign_fraction is None
    else:
        assert result.expected_sign_fraction is not None
    forged_intraday = (replace(drivers[0], availability_precision=AvailabilityPrecision.EXACT_TIMESTAMP,
                               status=drivers[0].status),) + drivers[1:]
    assert _run(targets, forged_intraday, hypothesis, Horizon.DAILY).windows[0].exclusions[0][1] == "PRIOR_DATE_ALIGNMENT_MISMATCH"
    with pytest.raises(ValueError, match="no R5"):
        AssociationSpec(hypothesis, Horizon.INTRADAY)


def test_version_linkage_and_no_unsupported_analyses():
    spec = AssociationSpec("XAG_CONFIRMATION", Horizon.INTRADAY)
    assert spec.hypothesis.version == "1.0.0"
    assert len(spec.hypothesis.fingerprint) == len(spec.fingerprint) == 64
    with pytest.raises(ValueError, match="exact R3"):
        AssociationSpec("XAG_CONFIRMATION", Horizon.INTRADAY, hypothesis_version="1.0.1")
    for name in ("XAG_LEAD_LAG", "XAG_DIVERGENCE", "DXY_INCREMENTAL", "FED_BROAD_USD_DECOUPLING"):
        with pytest.raises(ValueError, match="no R5"):
            AssociationSpec(name, Horizon.INTRADAY)
    with pytest.raises(ValueError, match="five-slot"):
        AssociationSpec("XAG_CONFIRMATION", Horizon.INTRADAY, window=20)


def test_fresh_process_determinism():
    script = ("from tests.test_ragnatela_r5 import metal_features,_run; "
              "a,b=metal_features((1,2,3,4,5,6),(1,2,3,4,5,6)); print(_run(a,b).fingerprint)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-B", "-c", script]
    first = subprocess.check_output(command, env=env, text=True).strip()
    second = subprocess.check_output(command, env=env, text=True).strip()
    targets, drivers = metal_features((1, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 6))
    assert first == second == _run(targets, drivers).fingerprint
