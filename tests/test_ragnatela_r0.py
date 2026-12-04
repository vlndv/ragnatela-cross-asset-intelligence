"""R0 contract checks; no provider, feature algorithm or live feed is used."""

from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import ast

import pytest

import ragnatela
from ragnatela.state import Candle, MarketState
from ragnatela import (
    CandleObservation, Context, ContextQuality, Evidence, EvidenceCategory,
    Frequency, Instrument, InstrumentKind, ObservationStatus, Provenance,
    ProviderFailure, ProviderFailureCode, ScalarObservation, Snapshot,
    SnapshotItem,
)
from ragnatela.contracts import Observation


T = datetime(2025, 1, 2, 12, tzinfo=timezone.utc)


def instrument(name="XAUUSD", kind=InstrumentKind.OBSERVED):
    return Instrument(name, "COMMODITY", "SPOT", "USD_PER_TROY_OUNCE", kind, "XAU", "USD")


def provenance(symbol="XAU_USD", captured_at=T):
    return Provenance("OANDA", symbol, "bar-1", sha256(b"raw bar").hexdigest(), captured_at)


def scalar(*, instrument_value=None, event_time=T, available_at=T, captured_at=T, value=Decimal("0")):
    return ScalarObservation(
        instrument=instrument_value or instrument(), event_time=event_time,
        available_at=available_at, frequency=Frequency.D1,
        unit="USD_PER_TROY_OUNCE", provenance=provenance(captured_at=captured_at),
        version="V1", value=value,
    )


def candle(**overrides):
    args = dict(
        instrument=instrument(), start_time=T - timedelta(minutes=5),
        event_time=T, available_at=T, frequency=Frequency.M5,
        unit="USD_PER_TROY_OUNCE", provenance=provenance(), version="V1",
        open=Decimal("1"), high=Decimal("2"), low=Decimal("0"),
        close=Decimal("1.5"), volume=Decimal("10"),
    )
    args.update(overrides)
    return CandleObservation(**args)


def test_instrument_identity_is_canonical_and_not_a_provider_ticker():
    first = instrument()
    assert first.fingerprint == instrument().fingerprint
    assert first.fingerprint != instrument("XAGUSD").fingerprint
    assert first.fingerprint != instrument(kind=InstrumentKind.DERIVED).fingerprint
    assert first.fingerprint == replace(first).fingerprint
    assert "provider_symbol" not in {item.name for item in fields(Instrument)}
    assert provenance("GOLD").provider_symbol != provenance().provider_symbol
    assert first.fingerprint == instrument().fingerprint
    with pytest.raises(FrozenInstanceError):
        first.canonical_id = "OTHER"
    with pytest.raises(ValueError, match="base and quote"):
        replace(first, quote=None)


@pytest.mark.parametrize("bad", ["xauusd", "XAU/USD", "", " XAUUSD "])
def test_instrument_rejects_noncanonical_id(bad):
    with pytest.raises(ValueError):
        instrument(bad)


def test_scalar_and_candle_are_unambiguous_and_have_distinct_fingerprints():
    assert scalar(value=Decimal("1.0")).fingerprint == scalar(value=Decimal("1.00")).fingerprint
    assert scalar(value=Decimal("1")).fingerprint != candle().fingerprint
    assert scalar().value == Decimal("0")
    assert candle().start_time < candle().event_time
    assert candle().volume == Decimal("10")
    with pytest.raises(ValueError, match="OHLC"):
        candle(high=Decimal("0.5"))
    with pytest.raises(ValueError, match="unsupported candle timeframe"):
        candle(frequency=Frequency.EVENT)
    with pytest.raises(TypeError, match="ScalarObservation or CandleObservation"):
        Observation(instrument=instrument(), event_time=T, available_at=T,
                    frequency=Frequency.D1, unit="USD_PER_TROY_OUNCE",
                    provenance=provenance(), version="V1")


def test_utc_event_capture_and_availability_are_distinct_and_fail_closed():
    plus_two = timezone(timedelta(hours=2))
    obs = scalar(event_time=T - timedelta(days=1), captured_at=T,
                 available_at=T + timedelta(minutes=1))
    assert obs.event_time < obs.provenance.captured_at < obs.available_at
    assert scalar(event_time=T.astimezone(plus_two)).event_time == T
    for change in (dict(event_time=T.replace(tzinfo=None)),
                   dict(available_at=T.replace(tzinfo=None)),
                   dict(captured_at=T.replace(tzinfo=None))):
        with pytest.raises(ValueError, match="timezone-aware"):
            scalar(**change)
    with pytest.raises(ValueError, match="availability"):
        scalar(event_time=T, available_at=T - timedelta(seconds=1))
    with pytest.raises(ValueError, match="availability"):
        scalar(event_time=T - timedelta(days=1), captured_at=T,
               available_at=T - timedelta(hours=1))


def test_observation_validates_units_frequency_and_values():
    with pytest.raises(ValueError, match="unit"):
        replace(scalar(), unit="PERCENT")
    with pytest.raises(ValueError, match="frequency"):
        replace(scalar(), frequency="D1")
    with pytest.raises(ValueError, match="finite Decimal"):
        replace(scalar(), value=Decimal("NaN"))
    with pytest.raises(ValueError, match="finite Decimal"):
        replace(scalar(), value=1.0)
    with pytest.raises(ValueError, match="volume"):
        candle(volume=Decimal("-1"))


def test_missing_is_not_zero_and_stale_is_not_fresh():
    observed = SnapshotItem(instrument(), ObservationStatus.FRESH, scalar())
    missing = SnapshotItem(instrument(), ObservationStatus.MISSING, reason_codes=("NO_SOURCE",))
    stale = SnapshotItem(instrument(), ObservationStatus.STALE, scalar(), ("AGE_EXCEEDED",))
    assert observed.observation.value == 0
    assert missing.observation is None
    assert stale.observation is not None and stale.status != observed.status
    assert Snapshot(T, (observed,)).fingerprint != Snapshot(T, (stale,)).fingerprint
    with pytest.raises(ValueError, match="presence"):
        SnapshotItem(instrument(), ObservationStatus.MISSING, scalar(), ("NO_SOURCE",))
    with pytest.raises(ValueError, match="reason"):
        SnapshotItem(instrument(), ObservationStatus.STALE, scalar())


def test_snapshot_rejects_future_and_duplicate_canonical_ids():
    observed = SnapshotItem(instrument(), ObservationStatus.FRESH, scalar())
    with pytest.raises(ValueError, match="future"):
        Snapshot(T - timedelta(seconds=1), (observed,))
    with pytest.raises(ValueError, match="duplicate canonical"):
        Snapshot(T, (observed, SnapshotItem(instrument(), ObservationStatus.MISSING,
                                           reason_codes=("NO_SOURCE",))))
    with pytest.raises(ValueError, match="timezone-aware"):
        Snapshot(T.replace(tzinfo=None), ())


def test_snapshot_order_and_fingerprint_do_not_depend_on_provider_order():
    gold = SnapshotItem(instrument(), ObservationStatus.FRESH, scalar())
    silver_instrument = Instrument("XAGUSD", "COMMODITY", "SPOT", "USD_PER_TROY_OUNCE",
                                   InstrumentKind.OBSERVED, "XAG", "USD")
    silver = SnapshotItem(silver_instrument, ObservationStatus.MISSING, reason_codes=("NO_SOURCE",))
    first = Snapshot(T, (silver, gold))
    second = Snapshot(T, (gold, silver))
    assert first.items == second.items
    assert [item.instrument.canonical_id for item in first.items] == ["XAGUSD", "XAUUSD"]
    assert first.fingerprint == second.fingerprint
    assert first.fingerprint == Snapshot(T.astimezone(timezone(timedelta(hours=2))),
                                         (gold, silver)).fingerprint


def test_evidence_and_context_are_observer_only_and_ordered():
    snapshot = Snapshot(T, (SnapshotItem(instrument(), ObservationStatus.FRESH, scalar()),))
    base = dict(instrument_ids=("XAUUSD",), as_of=T,
                source_snapshot_fingerprint=snapshot.fingerprint,
                status=ObservationStatus.FRESH, unit="RATIO", value=Decimal("0.1"))
    movement = Evidence(EvidenceCategory.NORMALIZED_MOVEMENT, "RETURN_1", **base)
    regime = Evidence(EvidenceCategory.REGIME, "VOLATILITY_STATE", **{**base, "value": "HIGH"})
    left = Context(T, snapshot.fingerprint, (regime, movement), ContextQuality.AVAILABLE)
    right = Context(T, snapshot.fingerprint, (movement, regime), ContextQuality.AVAILABLE)
    assert left.fingerprint == right.fingerprint
    assert [item.category for item in left.evidence] == [EvidenceCategory.NORMALIZED_MOVEMENT,
                                                         EvidenceCategory.REGIME]
    assert not ({"direction", "entry", "stop_loss", "take_profit", "size", "execute", "permission"}
                & {item.name for item in fields(Context) + fields(Evidence)})
    with pytest.raises(ValueError, match="quality"):
        Context(T, snapshot.fingerprint, (movement,), ContextQuality.PARTIAL)
    with pytest.raises(ValueError, match="another snapshot"):
        Context(T, "0" * 64, (movement,), ContextQuality.AVAILABLE)
    with pytest.raises(ValueError, match="exceeds as_of"):
        Context(T - timedelta(seconds=1), snapshot.fingerprint, (movement,), ContextQuality.AVAILABLE)


def test_partial_context_cannot_claim_available():
    snapshot = Snapshot(T, ())
    missing = Evidence(EvidenceCategory.CORRELATION, "ROLLING_CORR", ("XAUUSD", "DXY"), T,
                       snapshot.fingerprint, ObservationStatus.MISSING, "RATIO", None,
                       reason_codes=("INSUFFICIENT_PAIRS",))
    assert Context(T, snapshot.fingerprint, (missing,), ContextQuality.PARTIAL).quality is ContextQuality.PARTIAL
    with pytest.raises(ValueError, match="quality"):
        Context(T, snapshot.fingerprint, (missing,), ContextQuality.AVAILABLE)
    with pytest.raises(ValueError, match="presence"):
        replace(missing, value=Decimal("0"))


def test_provider_failure_is_typed_and_protocol_is_declarative():
    failure = ProviderFailure(ProviderFailureCode.UNKNOWN_INSTRUMENT, "XAUUSD", "NO_MAPPING")
    assert failure == ProviderFailure(ProviderFailureCode.UNKNOWN_INSTRUMENT, "XAUUSD", "NO_MAPPING")
    assert "observations" in ragnatela.ObservationProvider.__dict__
    assert "map_instrument" in ragnatela.ObservationProvider.__dict__


def test_no_spectral_or_belial_dependency_and_market_state_unchanged():
    root = Path(__file__).resolve().parents[1]
    for path in (root / "src" / "ragnatela").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        imports += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names]
        assert all(not name.startswith(("spectral", "belial")) for name in imports if name)
    assert {field.name for field in fields(MarketState)} == {"candle", "features"}
    market = MarketState(Candle("XAUUSD", T, "M5", 1.0, 2.0, 0.0, 1.5, 0.0, "TEST"))
    assert market.features == {}
    assert not any(name.lower().startswith(("trade", "broker", "execute")) for name in ragnatela.__all__)
