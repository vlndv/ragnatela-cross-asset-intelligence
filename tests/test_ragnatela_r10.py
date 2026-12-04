"""Repository-safe synthetic R10 replay; values have no empirical meaning."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import subprocess
import sys

import pytest

from ragnatela.state import Candle, MarketState
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, CandleObservation, EvidenceAuthority,
    Frequency, Instrument, InstrumentKind, PriorDateRule, Provenance,
    ScalarObservation, SnapshotPolicy,
)
from ragnatela.hypotheses import Horizon
from ragnatela.market_state import get_context, market_state_fingerprint
from ragnatela.regimes import RegimeSpec, RegimeState
from ragnatela.replay import ReplaySpec, replay


_START = datetime(2025, 1, 6, 12, tzinfo=timezone.utc)
_RETURNS = (1, 2, 1, 2, 1, 3, 1, 4, 2, 3, 1, 5)


def corpus(*, count=13, missing=False):
    xau = Instrument("XAUUSD", "METAL", "TEST", "USD_PER_TROY_OUNCE", InstrumentKind.OBSERVED)
    xag = Instrument("XAGUSD", "METAL", "TEST", "USD_PER_TROY_OUNCE", InstrumentKind.OBSERVED)
    levels = {"XAUUSD": Decimal("100"), "XAGUSD": Decimal("50")}
    observations = []
    slots = []
    for index in range(count):
        at = _START + timedelta(minutes=5 * index)
        slots.append(at)
        if index:
            change = Decimal(_RETURNS[index - 1]) / 100
            for key in levels:
                levels[key] *= 1 + change
        for instrument in (xau, xag):
            if missing and instrument.canonical_id == "XAGUSD" and index == count - 2:
                continue
            value = levels[instrument.canonical_id]
            observations.append(CandleObservation(
                instrument=instrument, event_time=at, available_at=at,
                start_time=at - timedelta(minutes=5), frequency=Frequency.M5,
                unit=instrument.unit, provenance=Provenance(
                    "TEST", instrument.canonical_id, "synthetic-r10", "a" * 64, at),
                version="V1", availability_authority=AvailabilityAuthority(
                    AvailabilityPrecision.CANDLE_CLOSE),
                evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
                open=value, high=value, low=value, close=value))
    end = slots[-1]
    state = MarketState(Candle("XAUUSD", end - timedelta(minutes=5), "M5", 1.0, 1.0,
                               1.0, 1.0, 0.0, "SYNTHETIC"), {"EXISTING": "retained"})
    spec = ReplaySpec("SYNTHETIC_METALS", end, Horizon.INTRADAY, tuple(slots),
                      (xau, xag), tuple(row.fingerprint for row in observations),
                      market_state_fingerprint(state),
                      SnapshotPolicy(allow_historical_representation=True),
                      RegimeSpec.for_horizon(Horizon.INTRADAY))
    return spec, tuple(observations), state


def daily_corpus():
    names = ("XAUUSD", "US02Y", "US10Y", "US10Y_REAL", "USD_INDEX_PROXY_FED_BROAD")
    instruments = tuple(Instrument(name, "RESEARCH", "TEST",
                        "USD_PER_TROY_OUNCE" if name == "XAUUSD" else
                        "INDEX_JAN_2006_100" if name.startswith("USD_INDEX") else
                        "PERCENT_PER_ANNUM", InstrumentKind.OBSERVED) for name in names)
    dates = []
    day = _START.date()
    while len(dates) < 13:
        if day.weekday() < 5:
            dates.append(day)
        day += timedelta(days=1)
    rows = []
    slots = []
    gold = Decimal("100")
    for index, day in enumerate(dates):
        at = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc)
        slots.append(at)
        gold *= 1 + Decimal(_RETURNS[index - 1] if index else 0) / 100
        rows.append(CandleObservation(
            instrument=instruments[0], event_time=at, available_at=at,
            start_time=at - timedelta(days=1), frequency=Frequency.D1,
            unit=instruments[0].unit,
            provenance=Provenance("TEST", "XAUUSD", "synthetic-r10-daily", "b" * 64, at),
            version="V1", availability_authority=AvailabilityAuthority(
                AvailabilityPrecision.CANDLE_CLOSE),
            evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
            open=gold, high=gold, low=gold, close=gold))
        prior = day - timedelta(days=1)
        while prior.weekday() >= 5:
            prior -= timedelta(days=1)
        for number, instrument in enumerate(instruments[1:]):
            value = (Decimal("100") + Decimal(index * index + number) if number == 3
                     else Decimal("4") + Decimal(index * index + number) / 100)
            rows.append(ScalarObservation(
                instrument=instrument, event_time=prior, available_at=None,
                frequency=Frequency.D1, unit=instrument.unit,
                provenance=Provenance("TEST", instrument.canonical_id,
                                      "synthetic-r10-daily", "c" * 64, at),
                version="V1", availability_authority=AvailabilityAuthority(
                    AvailabilityPrecision.DATE_LEVEL, prior),
                evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
                value=value))
    end = slots[-1]
    policy = SnapshotPolicy(True, prior_date_rules=tuple(
        PriorDateRule(name, 3) for name in names[1:]))
    base = MarketState(Candle("XAUUSD", end - timedelta(minutes=5), "M5",
                              1.0, 1.0, 1.0, 1.0, 0.0, "SYNTHETIC"))
    spec = ReplaySpec("SYNTHETIC_DAILY", end, Horizon.DAILY, tuple(slots),
                      instruments, tuple(row.fingerprint for row in rows),
                      market_state_fingerprint(base), policy,
                      RegimeSpec.for_horizon(Horizon.DAILY))
    return spec, tuple(rows), base


def _identity(result):
    return (result.specification_fingerprint, result.snapshot_fingerprints,
            result.feature_fingerprints, result.association_fingerprints,
            result.relationship_fingerprints, result.channel_fingerprints,
            result.regime_fingerprints, result.stage_statuses, result.context_fingerprint,
            result.final_market_state_fingerprint, result.fingerprint)


def test_spec_and_complete_stage_replay():
    spec, rows, base = corpus()
    first = replay(specification=spec, observations=rows, base_market_state=base)
    second = replay(specification=spec, observations=rows, base_market_state=base)
    assert _identity(first) == _identity(second)
    assert len(first.snapshot_fingerprints) == len(spec.slots)
    assert len(first.feature_fingerprints) == 4 * len(spec.slots)
    assert len(first.association_fingerprints) == len(first.relationship_fingerprints) == len(spec.slots)
    assert len(first.channel_fingerprints) == len(first.regime_fingerprints) == len(spec.slots)
    assert first.regime.state is RegimeState.INSUFFICIENT  # one active R8 channel
    assert first.regime.r7_links and first.regime.r7_links[0][3] == first.channel_fingerprints[-1][2]
    assert get_context(first.market_state).fingerprint == first.context_fingerprint
    assert first.base_market_state_fingerprint == market_state_fingerprint(base)
    assert first.final_market_state_fingerprint == market_state_fingerprint(first.market_state)
    assert first.market_state.features["EXISTING"] == "retained"
    assert get_context(base) is None
    assert first.market_state.features.keys() == {"EXISTING", "RAGNATELA_XAU"}
    assert first.regime.r7_links[0][0].value == "PRECIOUS_METALS"
    assert first.regime.channel_configurations[0][1:] == (
        "COHERENT", "COMPLETE", (("XAGUSD", "CONFIRMING"),))
    assert (first.as_of, "R5", "XAG_CONFIRMATION", "AVAILABLE") in first.stage_statuses
    assert (first.as_of, "R6", "XAG_CONFIRMATION", "CONFIRMING") in first.stage_statuses


def test_utc_slots_candle_and_exact_definitions():
    spec, rows, base = corpus()
    with pytest.raises(ValueError, match="aware UTC"):
        replace(spec, as_of=spec.as_of.replace(tzinfo=None))
    with pytest.raises(ValueError, match="aware UTC"):
        replace(spec, slots=spec.slots[:-1] + (spec.as_of.replace(tzinfo=None),))
    with pytest.raises(ValueError, match="strictly"):
        replace(spec, slots=spec.slots + (spec.as_of,))
    with pytest.raises(ValueError, match="exact R2/R8"):
        replace(spec, regime_spec=RegimeSpec.for_horizon(Horizon.DAILY))
    with pytest.raises(ValueError, match="unit mismatch"):
        replace(spec, instruments=(replace(spec.instruments[0], unit="WRONG"),
                                   spec.instruments[1]))
    future_base = replace(base, candle=replace(base.candle,
                          timestamp=base.candle.timestamp + timedelta(minutes=5)))
    with pytest.raises(ValueError, match="exactly"):
        replay(specification=spec, observations=rows, base_market_state=future_base)


def test_order_duplicates_future_prefix_and_conflict():
    spec, rows, base = corpus()
    expected = _identity(replay(specification=spec, observations=rows, base_market_state=base))
    assert _identity(replay(specification=spec, observations=rows[::-1],
                            base_market_state=base)) == expected
    assert _identity(replay(specification=spec, observations=rows + (rows[0],),
                            base_market_state=base)) == expected
    later = replace(rows[-1], event_time=spec.as_of + timedelta(minutes=5),
                    available_at=spec.as_of + timedelta(minutes=5),
                    start_time=spec.as_of,
                    provenance=replace(rows[-1].provenance,
                                       captured_at=spec.as_of + timedelta(minutes=5)))
    assert _identity(replay(specification=spec, observations=rows + (later,),
                            base_market_state=base)) == expected
    future_capture = replace(later,
                             evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED)
    assert _identity(replay(specification=spec, observations=rows + (future_capture,),
                            base_market_state=base)) == expected
    changed = replace(rows[0], close=rows[0].close + Decimal("0.1"),
                      high=rows[0].high + Decimal("0.1"))
    with pytest.raises(ValueError, match="unlisted"):
        replay(specification=spec, observations=rows + (changed,), base_market_state=base)
    conflict_spec = replace(spec, evidence_fingerprints=spec.evidence_fingerprints + (changed.fingerprint,))
    with pytest.raises(ValueError, match="conflicting"):
        replay(specification=conflict_spec, observations=rows + (changed,), base_market_state=base)


def test_every_intermediate_slot_has_the_same_causal_prefix():
    short_spec, short_rows, short_base = corpus(count=7)
    long_spec, long_rows, long_base = corpus()
    short = replay(specification=short_spec, observations=short_rows,
                   base_market_state=short_base)
    long = replay(specification=long_spec, observations=long_rows,
                  base_market_state=long_base)
    assert short.snapshot_fingerprints == long.snapshot_fingerprints[:7]
    for field in ("feature_fingerprints", "association_fingerprints",
                  "relationship_fingerprints", "channel_fingerprints",
                  "regime_fingerprints", "stage_statuses"):
        assert getattr(short, field) == tuple(row for row in getattr(long, field)
                                               if row[0] <= short.as_of)


def test_partial_missing_and_invalid_authority():
    spec, rows, base = corpus(missing=True)
    result = replay(specification=spec, observations=rows, base_market_state=base)
    assert result.regime.state is RegimeState.UNDEFINED
    assert result.regime.r7_links
    absent = replay(specification=replace(spec, evidence_fingerprints=()),
                    observations=(), base_market_state=base)
    assert absent.regime.coverage == (0, 1)
    assert get_context(absent.market_state).state == "UNDEFINED"
    assert absent.fingerprint == replay(specification=replace(spec, evidence_fingerprints=()),
                                        observations=(), base_market_state=base).fingerprint
    wrong_unit = replace(rows[0], instrument=replace(rows[0].instrument, unit="WRONG"),
                         unit="WRONG")
    with pytest.raises(ValueError, match="unlisted"):
        replay(specification=spec, observations=(wrong_unit,), base_market_state=base)
    unknown = replace(rows[0], evidence_authority=EvidenceAuthority.UNKNOWN)
    with pytest.raises(ValueError, match="unlisted"):
        replay(specification=spec, observations=(unknown,), base_market_state=base)
    wrong_frequency = replace(rows[0], frequency=Frequency.M15)
    with pytest.raises(ValueError, match="frequency"):
        replay(specification=replace(spec, evidence_fingerprints=(wrong_frequency.fingerprint,)),
               observations=(wrong_frequency,), base_market_state=base)


def test_daily_prior_date_and_r8_coverage_limit():
    spec, rows, base = daily_corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    assert result.regime.coverage[1] == 2
    assert result.regime.stale_channels
    assert result.regime.prior_date_channels
    assert result.regime.state in (RegimeState.INSUFFICIENT, RegimeState.UNDEFINED)
    assert _identity(replay(specification=spec, observations=rows[::-1],
                            base_market_state=base)) == _identity(result)


def test_foreign_sibling_feature_and_no_context_compatibility():
    spec, rows, base = corpus()
    foreign_key = "FOREIGN_INTELLIGENCE"
    foreign_value = ("opaque", "read-only")
    foreign_only = MarketState(base.candle, {**base.features, foreign_key: foreign_value})
    r_only = replay(specification=spec, observations=rows, base_market_state=base)
    with_foreign = replace(spec, base_market_state_fingerprint=market_state_fingerprint(foreign_only))
    both_ab = replay(specification=with_foreign, observations=rows, base_market_state=foreign_only)
    both_ba = MarketState(r_only.market_state.candle,
                          {foreign_key: foreign_value, **r_only.market_state.features})
    assert get_context(base) is None and get_context(foreign_only) is None
    assert foreign_key not in r_only.market_state.features
    assert market_state_fingerprint(both_ab.market_state) == market_state_fingerprint(both_ba)
    assert get_context(both_ab.market_state).fingerprint == r_only.context_fingerprint
    assert market_state_fingerprint(base) == r_only.base_market_state_fingerprint
    with pytest.raises(ValueError, match="conflicting"):
        replay(specification=replace(spec, evidence_fingerprints=(),
                                     base_market_state_fingerprint=market_state_fingerprint(r_only.market_state)),
               observations=(),
               base_market_state=r_only.market_state)


def test_fresh_process_offline_without_local_store():
    spec, rows, base = corpus()
    expected = replay(specification=spec, observations=rows, base_market_state=base)
    code = ("import json, socket; socket.socket=lambda *a,**k: (_ for _ in ()).throw("
            "AssertionError('network')); from tests.test_ragnatela_r10 import corpus; "
            "from tests.test_ragnatela_r10 import _identity; "
            "from ragnatela.replay import replay; s,o,b=corpus(); r=replay("
            "specification=s,observations=o,base_market_state=b); "
            "print(json.dumps(_identity(r)))")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", RAGNATELA_DATA_ROOT="Z:/no-private-store")
    command = [sys.executable, "-B", "-c", code]
    actual = json.dumps(_identity(expected))
    assert subprocess.check_output(command, env=env, text=True).strip() == actual
    assert subprocess.check_output(command, env=env, text=True).strip() == actual
