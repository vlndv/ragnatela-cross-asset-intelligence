"""R2 offline time firewall, using invented data and pinned Board facts only."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import pytest

from ragnatela.canonical import canonical_json_bytes
from ragnatela import (
    AcquisitionReceipt, AvailabilityAuthority, AvailabilityPrecision,
    CandleObservation, EvidenceAuthority, Frequency, Instrument, InstrumentKind,
    ObservationStatus, PriorDateRule, Provenance, ScalarObservation,
    Snapshot, SnapshotItem, SnapshotPolicy, TimedAgeRule, build_snapshot,
)
from ragnatela.board import map_release
from ragnatela.local_data import LocalCandleStore, map_candles, map_instrument
from ragnatela.providers import ProviderFailure, ProviderFailureCode


UTC = timezone.utc
T = datetime(2025, 1, 3, 12, tzinfo=UTC)
GOLD = map_instrument("OANDA", "XAU_USD")
SILVER = map_instrument("OANDA", "XAG_USD")
DXY = Instrument("DXY", "FX_INDEX", "ICE_DXY", "INDEX_POINTS", InstrumentKind.OBSERVED)
PROXY = Instrument("USD_INDEX_PROXY_FED_BROAD", "FX_INDEX", "FED_NOMINAL_BROAD_DOLLAR",
                   "INDEX_JAN_2006_100", InstrumentKind.OBSERVED)


def candle(close=T, instrument=GOLD, value="100", evidence=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION):
    capture = close + timedelta(days=1) if evidence is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION else close
    return CandleObservation(
        instrument=instrument, start_time=close - timedelta(minutes=5),
        event_time=close, available_at=close, frequency=Frequency.M5, unit=instrument.unit,
        provenance=Provenance("SYNTHETIC", instrument.canonical_id, "invented-test",
                              sha256(f"{instrument.canonical_id}-{close}-{value}".encode()).hexdigest(), capture),
        version="TEST_V1", availability_authority=AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE),
        evidence_authority=evidence, open=Decimal(value), high=Decimal(value),
        low=Decimal(value), close=Decimal(value),
    )


def research(**kwargs):
    return SnapshotPolicy(allow_historical_representation=True, **kwargs)


def age_rule(instrument=GOLD):
    return TimedAgeRule(instrument.canonical_id, Frequency.M5, timedelta(minutes=2), timedelta(minutes=8))


def test_utc_and_preclose_future_matrix():
    observed = candle()
    policy = research(timed_age_rules=(age_rule(),))
    with pytest.raises(ValueError, match="timezone-aware"):
        build_snapshot(as_of=T.replace(tzinfo=None), instruments=(GOLD,),
                       observations={"XAUUSD": (observed,)}, policy=policy)
    before = build_snapshot(as_of=T - timedelta(microseconds=1), instruments=(GOLD,),
                            observations={"XAUUSD": (observed,)}, policy=policy)
    assert before.items[0].status is ObservationStatus.MISSING
    assert before.items[0].reason_codes == ("FUTURE_OBSERVATION",)
    at = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (observed,)}, policy=policy)
    assert at.items[0].status is ObservationStatus.FRESH
    after = build_snapshot(as_of=T + timedelta(minutes=3), instruments=(GOLD,),
                           observations={"XAUUSD": (candle(T + timedelta(minutes=5)), observed)}, policy=policy)
    assert after.items[0].observation == observed
    assert after.items[0].status is ObservationStatus.STALE
    assert after.items[0].reason_codes == ("AGE_EXCEEDED",)
    expired = build_snapshot(as_of=T + timedelta(minutes=9), instruments=(GOLD,),
                             observations={"XAUUSD": (observed,)}, policy=policy)
    assert expired.items[0].status is ObservationStatus.MISSING
    assert "AGE_LIMIT" in expired.items[0].reason_codes
    assert build_snapshot(as_of=T + timedelta(seconds=1), instruments=(GOLD,),
                          observations={"XAUUSD": (observed,)}, policy=research()).items[0].status is ObservationStatus.MISSING


def test_strict_research_and_authority_preservation():
    observed = candle()
    strict = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (observed,)})
    assert strict.items[0].status is ObservationStatus.REJECTED
    assert strict.completeness["authority_excluded"] == 1
    admitted = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (observed,)},
                              policy=research())
    assert admitted.items[0].observation.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert admitted.fingerprint != strict.fingerprint
    assert admitted.fingerprint != build_snapshot(as_of=T, instruments=(GOLD,),
                                                 observations={"XAUUSD": (observed,)},
                                                 policy=research(timed_age_rules=(age_rule(),))).fingerprint
    unknown = replace(observed, evidence_authority=EvidenceAuthority.UNKNOWN,
                      provenance=replace(observed.provenance, captured_at=T))
    assert build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (unknown,)},
                          policy=research()).items[0].status is ObservationStatus.REJECTED
    certified = candle(evidence=EvidenceAuthority.POINT_IN_TIME_CERTIFIED)
    assert build_snapshot(as_of=T, instruments=(GOLD,),
                          observations={"XAUUSD": (certified,)}).items[0].status is ObservationStatus.FRESH


def test_date_level_current_prior_future_and_no_invented_time():
    fact = ScalarObservation(
        instrument=PROXY, event_time=date(2025, 1, 2), available_at=None,
        frequency=Frequency.D1, unit=PROXY.unit,
        provenance=Provenance("SYNTHETIC", "BROAD", "invented-test", sha256(b"broad").hexdigest(), T),
        version="TEST_V1", availability_authority=AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, date(2025, 1, 3)),
        evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
        value=Decimal("0"),
    )
    policy = research(prior_date_rules=(PriorDateRule(PROXY.canonical_id, 1),))
    today = build_snapshot(as_of=T, instruments=(PROXY,), observations={PROXY.canonical_id: (fact,)}, policy=policy)
    assert today.items[0].status is ObservationStatus.REJECTED
    assert today.items[0].reason_codes == ("DATE_LEVEL_INTRADAY",)
    later = build_snapshot(as_of=T + timedelta(days=1), instruments=(PROXY,),
                           observations={PROXY.canonical_id: (fact,)}, policy=policy)
    item = later.items[0]
    assert item.status is ObservationStatus.STALE and item.reason_codes == ("PRIOR_DATE",)
    assert item.observation.value == 0 and item.observation.event_time == date(2025, 1, 2)
    assert item.observation.available_at is None
    assert item.observation.availability_authority.date == date(2025, 1, 3)
    assert build_snapshot(as_of=T + timedelta(days=1), instruments=(PROXY,),
                          observations={PROXY.canonical_id: (fact,)},
                          policy=research()).items[0].status is ObservationStatus.REJECTED
    future = replace(fact, event_time=date(2025, 1, 6),
                     availability_authority=AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, date(2025, 1, 6)))
    assert build_snapshot(as_of=T, instruments=(PROXY,), observations={PROXY.canonical_id: (future,)},
                          policy=policy).items[0].status is ObservationStatus.MISSING
    with pytest.raises(ValueError, match="stale"):
        Snapshot(T + timedelta(days=1), (SnapshotItem(PROXY, ObservationStatus.FRESH, fact),), policy)
    claimed_certified = replace(fact, evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED,
                                provenance=replace(fact.provenance, captured_at=T + timedelta(days=2)))
    assert build_snapshot(as_of=T + timedelta(days=1), instruments=(PROXY,),
                          observations={PROXY.canonical_id: (claimed_certified,)},
                          policy=SnapshotPolicy(prior_date_rules=(PriorDateRule(PROXY.canonical_id, 1),))).items[0].status is ObservationStatus.MISSING


def test_weekend_holiday_utc_session_age_and_dst_dates():
    rule = PriorDateRule(PROXY.canonical_id, 1, (date(2025, 1, 6),))
    assert rule.closed_dates == (date(2025, 1, 6),)
    friday = date(2025, 1, 3)
    fact = ScalarObservation(
        instrument=PROXY, event_time=friday, available_at=None,
        frequency=Frequency.D1, unit=PROXY.unit,
        provenance=Provenance("SYNTHETIC", "BROAD", "invented-test", sha256(b"friday").hexdigest(), T),
        version="TEST_V1", availability_authority=AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, friday),
        evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION, value=Decimal("1"))
    policy = research(prior_date_rules=(rule,))
    for day in (4, 5, 6, 7):
        result = build_snapshot(as_of=datetime(2025, 1, day, 12, tzinfo=UTC),
                                instruments=(PROXY,), observations={PROXY.canonical_id: (fact,)}, policy=policy)
        assert result.items[0].status is ObservationStatus.STALE
    assert build_snapshot(as_of=datetime(2025, 1, 8, 12, tzinfo=UTC), instruments=(PROXY,),
                          observations={PROXY.canonical_id: (fact,)}, policy=policy).items[0].status is ObservationStatus.MISSING
    assert policy.fingerprint != research(prior_date_rules=(PriorDateRule(PROXY.canonical_id, 1),)).fingerprint
    # UTC boundaries are unchanged by the spring London and New York clock changes.
    spring = datetime(2025, 3, 30, 1, tzinfo=UTC)
    obs = candle(close=spring)
    assert build_snapshot(as_of=spring, instruments=(GOLD,), observations={"XAUUSD": (obs,)},
                          policy=research()).items[0].status is ObservationStatus.FRESH
    assert build_snapshot(as_of=spring - timedelta(microseconds=1), instruments=(GOLD,),
                          observations={"XAUUSD": (obs,)}, policy=research()).items[0].status is ObservationStatus.MISSING


def test_mixed_frequency_inactive_missing_failure_and_order():
    observed = candle()
    failure = ProviderFailure(ProviderFailureCode.SOURCE_UNAVAILABLE, "XAGUSD", "LOCAL_PAYLOAD_UNAVAILABLE")
    mapping = {"XAUUSD": (observed,), "XAGUSD": failure, "DXY": (observed,)}
    policy = research()
    a = build_snapshot(as_of=T, instruments=(GOLD, SILVER, DXY, PROXY), observations=mapping, policy=policy)
    b = build_snapshot(as_of=T, instruments=(PROXY, DXY, SILVER, GOLD), observations=mapping, policy=policy)
    assert a.fingerprint == b.fingerprint
    assert [item.instrument.canonical_id for item in a.items] == ["DXY", "USD_INDEX_PROXY_FED_BROAD", "XAGUSD", "XAUUSD"]
    assert a.completeness == {"requested": 4, "available": 1, "prior_stale": 0,
                              "missing": 2, "authority_excluded": 0, "inactive": 1, "conflict": 0}
    assert a.items[0].status is ObservationStatus.UNSUPPORTED
    assert a.items[1].status is ObservationStatus.MISSING
    assert a.items[2].status is ObservationStatus.MISSING
    assert a.items[3].observation == observed


def test_duplicate_conflict_and_deterministic_selection():
    older = candle(T - timedelta(minutes=5), value="99")
    latest = candle()
    policy = research(timed_age_rules=(age_rule(),))
    first = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (older, latest, latest)}, policy=policy)
    reverse = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": (latest, older)}, policy=policy)
    assert first.fingerprint == reverse.fingerprint
    assert first.items[0].observation == latest
    conflict = candle(value="101")
    for rows in ((latest, conflict), (conflict, latest)):
        result = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": rows}, policy=policy)
        assert result.items[0].status is ObservationStatus.CONFLICT
        assert result.items[0].observation is None
        assert result.items[0].reason_codes == ("SAME_AUTHORITY_CONFLICT",)


def test_unexpected_provider_failure_isolated():
    class BrokenRows:
        def __iter__(self):
            raise RuntimeError("provider failed")

    result = build_snapshot(as_of=T, instruments=(GOLD, SILVER),
                            observations={"XAUUSD": (candle(),), "XAGUSD": BrokenRows()},
                            policy=research())
    assert result.items[0].status is ObservationStatus.CONFLICT
    assert result.items[0].reason_codes == ("SOURCE_FAILURE",)
    assert result.items[1].status is ObservationStatus.FRESH


def test_local_store_absence_and_offline_board_mapping(tmp_path):
    fixture = json.loads((Path(__file__).parent / "fixtures" / "ragnatela_r1r4" / "synthetic_metals.json").read_text())
    payload = fixture["cases"]["gold_complete"]
    acquisition = AcquisitionReceipt(
        instrument=map_instrument("SYNTHETIC", "SYNTH_XAU"),
        provenance=Provenance("SYNTHETIC", "SYNTH_XAU", "synthetic-fixture",
                              sha256(canonical_json_bytes(payload)).hexdigest(), T),
        request_parameters=(("granularity", "M5"),), source_event_time=T - timedelta(minutes=5),
        frequency=Frequency.M5, complete=True, mapping_version="SYNTHETIC_TEST_V1",
        availability_authority=AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE),
        evidence_authority=EvidenceAuthority.UNKNOWN, retention_ref="synthetic-fixture")
    store = LocalCandleStore(root=tmp_path, environment={})
    absent = store.load(acquisition)
    assert isinstance(absent, ProviderFailure)
    missing = build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": absent}, policy=research())
    assert missing.items[0].status is ObservationStatus.MISSING
    path = store.path_for(acquisition)
    path.parent.mkdir(parents=True)
    path.write_bytes(canonical_json_bytes(payload))
    loaded = store.load(acquisition)
    assert loaded == map_candles(payload, acquisition)
    assert build_snapshot(as_of=T, instruments=(GOLD,), observations={"XAUUSD": loaded},
                          policy=research()).items[0].status is ObservationStatus.REJECTED
    board = json.loads((Path(__file__).parent / "fixtures" / "ragnatela_r1r2" / "h10_20260921.json").read_text())
    fact, _ = map_release(board)[0]
    assert fact.instrument.canonical_id == PROXY.canonical_id
    board_policy = research(prior_date_rules=(PriorDateRule(PROXY.canonical_id, 1),))
    result = build_snapshot(as_of=datetime(2026, 9, 22, 12, tzinfo=UTC), instruments=(PROXY, DXY),
                            observations={PROXY.canonical_id: (fact,)}, policy=board_policy)
    assert result.items[0].status is ObservationStatus.UNSUPPORTED
    assert result.items[1].status is ObservationStatus.STALE
    assert result.items[1].observation.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION


def test_mixed_m5_and_date_level_snapshot_is_partial_and_deterministic():
    board = json.loads((Path(__file__).parent / "fixtures" / "ragnatela_r1r2" / "h10_20260921.json").read_text())
    fact, _ = map_release(board)[0]
    when = datetime(2026, 9, 22, 12, tzinfo=UTC)
    metal = candle(close=when)
    policy = research(prior_date_rules=(PriorDateRule(PROXY.canonical_id, 1),))
    supplied = {PROXY.canonical_id: (fact,), GOLD.canonical_id: (metal,)}
    first = build_snapshot(as_of=when, instruments=(GOLD, PROXY, DXY), observations=supplied, policy=policy)
    second = build_snapshot(as_of=when, instruments=(DXY, PROXY, GOLD), observations=supplied, policy=policy)
    assert first.fingerprint == second.fingerprint
    assert first.completeness == {"requested": 3, "available": 2, "prior_stale": 1,
                                  "missing": 0, "authority_excluded": 0, "inactive": 1, "conflict": 0}
    assert first.items[1].observation.event_time == fact.event_time
    assert first.items[1].observation.available_at is None
