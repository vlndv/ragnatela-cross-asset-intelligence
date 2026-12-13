"""R11 adversarial synthetic audit; no empirical prices or trading inference."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, ROUND_DOWN, localcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from ragnatela.canonical import canonical_json_bytes
from ragnatela.state import MarketState
from ragnatela.alignment import build_snapshot
from ragnatela.association import AssociationSpec, AssociationStatus
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, EvidenceAuthority, Frequency,
    ObservationStatus, SnapshotPolicy, TimedAgeRule,
)
from ragnatela.driver_registry import REGISTRY
from ragnatela.features import FeatureKind as K, FeatureStatus as S, calculate_feature
from ragnatela.hypotheses import Channel, Horizon
from ragnatela.local_data import LocalCandleStore, map_candles
from ragnatela.market_state import (
    FEATURE_KEY, attach_regime, context_bytes, context_from_bytes, from_regime,
    get_context, market_state_bytes, market_state_fingerprint,
)
from ragnatela.providers import ProviderFailure, ProviderFailureCode
from ragnatela.regimes import RegimeSpec, RegimeState, describe_regime
from ragnatela.relationship import RelationshipSpec, RelationshipState, analyze_relationship
from ragnatela.replay import replay
from ragnatela.transmission import ChannelState, aggregate_channel
from tests.test_ragnatela_r1_r4_local_data import cases, receipt
from tests.test_ragnatela_r4 import timed_rows, calc
from tests.test_ragnatela_r5 import metal_features, daily_features, _run as association
from tests.test_ragnatela_r6 import _case, _run as relationship
from tests.test_ragnatela_r7 import _synthetic_rates
from tests.test_ragnatela_r8 import _at, _row, _regime
from tests.test_ragnatela_r9 import state
from tests.test_ragnatela_r10 import corpus, daily_corpus, _identity


def test_decimal_identity_is_exact_and_process_context_independent():
    row = timed_rows((100, 110))[-1].items[0].observation
    a = replace(row, value=Decimal("1.1234567890123456789012345678901234"))
    b = replace(row, value=Decimal("1.1234567890123456789012345678901235"))
    expected = a.fingerprint
    assert expected != b.fingerprint  # distinct semantics must never collide
    with localcontext() as ctx:
        ctx.prec = 6
        assert a.fingerprint == expected
        assert a.fingerprint != b.fingerprint


def test_replay_identity_under_decimal_precision_changes():
    spec, rows, base = corpus()
    expected = _identity(replay(specification=spec, observations=rows, base_market_state=base))
    with localcontext() as ctx:
        ctx.prec = 8
        assert _identity(replay(specification=spec, observations=rows, base_market_state=base)) == expected


def test_transition_multi_channel_order_is_canonical():
    a = _regime(0)
    b = _regime(1, history=(a,))
    first = _regime(2, usd=RelationshipState.NON_CONFIRMING,
                    rates=RelationshipState.DIVERGENT, history=(a, b))
    rows = (_row(Channel.RATES, 3, RelationshipState.DIVERGENT),
            _row(Channel.USD, 3, RelationshipState.NON_CONFIRMING))
    spec = RegimeSpec.for_horizon(Horizon.DAILY)
    forward = describe_regime(specification=spec, as_of=_at(3), channels=rows, history=(a, b, first))
    reverse = describe_regime(specification=spec, as_of=_at(3), channels=rows[::-1], history=(a, b, first))
    assert forward.state is RegimeState.TRANSITIONING
    assert forward.transition.changed_channels == (Channel.RATES, Channel.USD)
    assert reverse.fingerprint == forward.fingerprint


@pytest.mark.parametrize("field,value", [
    ("r7_links", (([], "id", "a" * 64, "b" * 64),)),
    ("conflicts", (("RATES", "USD", []),)),
    ("r7_conflicts", (("RATES", "a" * 64, "b" * 64, []),)),
    ("evidence_support", (("active_channels", []),)),
    ("missing_channels", ([],)),
    ("transition_fingerprint", "not-a-digest"),
])
def test_handoff_rejects_mutable_nested_or_invalid_fields(field, value):
    with pytest.raises(ValueError):
        replace(from_regime(_regime(0)), **{field: value})


def test_stale_scaled_input_remains_stale_when_r6_is_undefined():
    r5, target, driver = _case((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    result = analyze_relationship(specification=RelationshipSpec("XAG_CONFIRMATION", Horizon.INTRADAY),
                                  association=r5, target_move=target,
                                  driver_move=replace(driver, status=S.STALE, reason_codes=("AGE_EXCEEDED",)))
    assert result.state is RelationshipState.UNDEFINED
    assert result.stale


def test_local_json_duplicate_keys_fail_closed(tmp_path):
    payload = cases()["gold_complete"]
    acquisition = receipt(payload)
    store = LocalCandleStore(tmp_path, {})
    path = store.path_for(acquisition)
    path.parent.mkdir(parents=True)
    raw = canonical_json_bytes(payload)
    path.write_bytes(raw.replace(b'"granularity":"M5"', b'"granularity":"M15","granularity":"M5"'))
    result = store.load(acquisition)
    assert isinstance(result, ProviderFailure)
    assert result.code is ProviderFailureCode.CONFLICT


@pytest.mark.parametrize("offset,expected", [(-1, ObservationStatus.MISSING),
                                            (0, ObservationStatus.FRESH), (1, ObservationStatus.STALE)])
def test_candle_eligibility_microsecond_boundaries(offset, expected):
    spec, rows, _ = corpus(count=2)
    row = rows[-1]
    policy = SnapshotPolicy(True, timed_age_rules=(TimedAgeRule(
        row.instrument.canonical_id, Frequency.M5, timedelta(0), timedelta(seconds=1)),))
    snapshot = build_snapshot(as_of=row.available_at + timedelta(microseconds=offset),
                              instruments=(row.instrument,), observations={row.instrument.canonical_id: (row,)},
                              policy=policy)
    assert snapshot.items[0].status is expected


def test_offset_equivalence_duplicates_naive_and_conflicts():
    spec, rows, _ = corpus(count=2)
    row = rows[-1]
    offset = timezone(timedelta(hours=5, minutes=30))
    equivalent = replace(row, event_time=row.event_time.astimezone(offset),
                         available_at=row.available_at.astimezone(offset), start_time=row.start_time.astimezone(offset),
                         provenance=replace(row.provenance, captured_at=row.provenance.captured_at.astimezone(offset)))
    assert row.fingerprint == equivalent.fingerprint
    def snapshot(values):
        return build_snapshot(as_of=spec.as_of, instruments=(row.instrument,),
                              observations={row.instrument.canonical_id: values}, policy=spec.policy)
    assert snapshot((row,)).fingerprint == snapshot((equivalent, row)).fingerprint
    conflict = replace(row, high=row.high + 1, close=row.close + 1)
    assert snapshot((row, conflict)).items[0].status is ObservationStatus.CONFLICT
    assert snapshot((row, conflict)).fingerprint == snapshot((conflict, row)).fingerprint
    with pytest.raises(ValueError):
        replace(row, available_at=row.available_at.replace(tzinfo=None))


@pytest.mark.parametrize("hour", [0, 8, 13, 17])
def test_date_level_cannot_claim_arbitrary_intraday_precision(hour):
    spec, rows, _ = daily_corpus()
    row = next(r for r in rows if r.instrument.canonical_id == "US10Y")
    invented = datetime.combine(row.event_time, datetime.min.time(), timezone.utc).replace(hour=hour)
    with pytest.raises(ValueError):
        replace(row, available_at=invented)
    with pytest.raises(ValueError):
        replace(row, availability_authority=AvailabilityAuthority(AvailabilityPrecision.EXACT_TIMESTAMP),
                available_at=invented)
    same_day = build_snapshot(as_of=invented, instruments=(row.instrument,),
                              observations={row.instrument.canonical_id: (row,)}, policy=spec.policy)
    assert same_day.items[0].observation is None


@pytest.mark.parametrize("kind,window", [(K.SIMPLE_RETURN, None), (K.LOG_RETURN, None),
                                       (K.Z_SCORE, 5), (K.VOLATILITY_SCALED_MOVE, 5)])
def test_r4_prefix_warmup_and_future_snapshot_attack(kind, window):
    rows = timed_rows((100, 101, 103, 104, 108, 109, 115))
    short = calc(rows[:4], kind, window)
    assert short.fingerprint == calc(rows[:4], kind, window).fingerprint
    if window:
        assert short.status is S.WARMUP
    with pytest.raises(ValueError):
        replace(rows[0], items=rows[-1].items)
    with pytest.raises(ValueError):
        calc(rows[:3] + (rows[-1], rows[3]), kind, window)


def test_r2_prefix_future_capture_and_no_authority_upgrade():
    spec, rows, _ = corpus()
    at = spec.slots[4]
    def snapshot(values):
        return build_snapshot(as_of=at, instruments=spec.instruments,
                              observations={i.canonical_id: tuple(r for r in values if r.instrument == i)
                                            for i in spec.instruments}, policy=spec.policy)
    prefix = tuple(r for r in rows if r.event_time <= at)
    assert snapshot(prefix).fingerprint == snapshot(rows).fingerprint
    row = rows[8]
    with pytest.raises(ValueError):
        replace(row, evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED,
                provenance=replace(row.provenance, captured_at=spec.as_of))
    strict = build_snapshot(as_of=at, instruments=(row.instrument,),
                            observations={row.instrument.canonical_id: (row,)})
    assert strict.items[0].observation is None


@pytest.mark.parametrize("name", ["US02Y", "US10Y", "US10Y_REAL"])
def test_cross_frequency_no_rates_m5_pairing_or_unit_confusion(name):
    with pytest.raises(ValueError):
        AssociationSpec({"US02Y": "US02Y_POLICY", "US10Y": "US10Y_NOMINAL",
                         "US10Y_REAL": "US10Y_REAL_OPPORTUNITY_COST"}[name], Horizon.INTRADAY)
    rows = timed_rows(("4.25", "4.30"), name)
    assert calc(rows, K.BASIS_POINT_CHANGE, name=name).value == Decimal(5)
    assert calc(rows, K.SIMPLE_RETURN, name=name).status is S.UNSUPPORTED


def test_r5_prefix_sparse_constant_pairing_and_weakest_authority():
    targets, drivers = metal_features((1, 2, 1, 2, 1, 3, 1, 4), (1, 2, 1, 2, 1, 3, 1, 4), mixed=True)
    at = datetime.fromisoformat(targets[4].as_of.replace("Z", "+00:00"))
    prefix = association(targets[:5], drivers[:5], cutoff=at)
    assert prefix.fingerprint == association(targets, drivers, cutoff=at).fingerprint
    assert prefix.latest.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    sparse = association(targets, drivers[:-1])
    assert sparse.latest.coefficient is None and sparse.latest.coverage < 1
    constant = metal_features((1,) * 6, (1, 2, 3, 4, 5, 6))
    assert association(*constant).latest.status is AssociationStatus.UNDEFINED
    assert association(*constant).latest.coefficient is None
    wrong = replace(drivers[-1], frequency=Frequency.D1)
    assert association(targets, drivers[:-1] + (wrong,)).latest.coefficient is None
    assert association(targets[::-1], drivers[::-1], cutoff=at).fingerprint == prefix.fingerprint
    with pytest.raises(ValueError):
        AssociationSpec("XAG_CONFIRMATION", Horizon.INTRADAY, window=4)


@pytest.mark.parametrize("last,expected", [("-0.1", RelationshipState.NON_CONFIRMING),
                                          ("-3", RelationshipState.DIVERGENT),
                                          ("3", RelationshipState.CONFIRMING)])
def test_r6_descriptive_states_and_no_reversal_inference(last, expected):
    result = relationship((1, 2, 1, 2, 1, last), (1, 2, 1, 2, 1, 3))
    assert result.observation_state is expected
    assert not hasattr(result, "direction") and not hasattr(result, "signal_type")
    assert not {"BUY", "SELL", "REVERSAL"} & set(RelationshipState.__members__)
    uncertain = relationship((1, 2, 1, 2, 1, last), (1, 2, 1, 2, 1, 3), hypothesis="XAG_DIVERGENCE")
    assert uncertain.state is RelationshipState.UNDEFINED and uncertain.disagreement is None


def test_r7_conflict_redundancy_duplicate_and_future_fail_closed():
    spec, rows, at = _synthetic_rates((RelationshipState.CONFIRMING,
                                      RelationshipState.CONFIRMING, RelationshipState.DIVERGENT))
    result = aggregate_channel(specification=spec, as_of=at, relationships=rows)
    assert result.state is ChannelState.CONFLICTING and len(result.conflicts) == 2
    assert len(result.redundant_pairs) == 3
    assert result.fingerprint == aggregate_channel(specification=spec, as_of=at, relationships=rows[::-1]).fingerprint
    for injected in (rows + (rows[0],), (replace(rows[0], as_of=_at(1)),) + rows[1:]):
        with pytest.raises(ValueError):
            aggregate_channel(specification=spec, as_of=at, relationships=injected)


def test_r8_future_history_raw_bypass_and_prefix_support():
    past = _regime(0)
    current = _regime(1, history=(past,))
    assert current.fingerprint == _regime(1, history=(past,)).fingerprint
    with pytest.raises(ValueError):
        _regime(1, history=(past, _regime(2)))
    with pytest.raises(ValueError):
        _regime(1, history=(past, past))
    spec, rows, base = corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    assert result.regime.state is RegimeState.INSUFFICIENT
    assert result.regime.single_driver_channels == (Channel.PRECIOUS_METALS,)
    assert result.regime.transition is None
    with pytest.raises(ValueError):
        describe_regime(specification=RegimeSpec.for_horizon(Horizon.INTRADAY),
                        as_of=result.as_of, channels=(rows[0],))


def test_daily_stale_prior_date_survives_r4_through_r10():
    target, driver = daily_features()
    r5 = association(target, driver, "US10Y_REAL_OPPORTUNITY_COST", Horizon.DAILY)
    assert driver[-1].status is S.STALE
    assert r5.latest.stale_count == r5.latest.prior_date_count == 5
    spec, rows, base = daily_corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    handoff = get_context(result.market_state)
    assert handoff.stale_channels == handoff.prior_date_channels == ("RATES", "USD")
    assert handoff.state in ("UNDEFINED", "INSUFFICIENT")
    assert handoff.evidence_authority != EvidenceAuthority.POINT_IN_TIME_CERTIFIED.value
    assert handoff.availability_precision not in ("EXACT_TIMESTAMP", "CANDLE_CLOSE")


@pytest.mark.parametrize("attack", ["missing", "extra", "enum", "duplicate", "noncanonical", "nan"])
def test_handoff_serialization_schema_closure(attack):
    handoff = from_regime(_regime(0))
    raw = context_bytes(handoff)
    payload = json.loads(raw)
    if attack == "missing":
        payload.pop("state")
    elif attack == "extra":
        payload["order_authority"] = True
    elif attack == "enum":
        payload["state"] = "BUY_GOLD"
    elif attack == "nan":
        payload["persistence"] = float("nan")
    elif attack == "duplicate":
        raw = b'{"state":"BUY_GOLD",' + raw[1:]
    elif attack == "noncanonical":
        raw = json.dumps(payload, indent=2).encode()
    if attack in ("missing", "extra", "enum", "nan"):
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ValueError):
        context_from_bytes(raw)
    assert context_from_bytes(context_bytes(handoff)).fingerprint == handoff.fingerprint
    if attack != "nan":
        assert canonical_json_bytes(dict(reversed(list(payload.items())))) == canonical_json_bytes(payload)


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_nonfinite_observations_rejected(value):
    row = timed_rows((100, 101))[-1].items[0].observation
    with pytest.raises(ValueError):
        replace(row, value=Decimal(value))


def test_numeric_zero_extremes_near_variance_and_invalid_log():
    row = timed_rows((100, 101))[-1].items[0].observation
    assert replace(row, value=Decimal("-0")).fingerprint == replace(row, value=Decimal("0.00")).fingerprint
    for values in (("1e-100", "2e-100"), ("1e100", "2e100")):
        assert calc(timed_rows(values), K.SIMPLE_RETURN).value == 1
    near = timed_rows(("1", "1.00000000000000000001"))
    assert calc(near, K.Z_SCORE, 2).status is S.AVAILABLE
    assert calc(timed_rows((0, 1)), K.LOG_RETURN).status is S.INVALID_DOMAIN
    assert calc(timed_rows((1, 1)), K.Z_SCORE, 2).value is None


def test_r3_semantic_mutation_changes_identity_and_order_is_noise():
    hypothesis = REGISTRY.hypotheses[0]
    assert replace(hypothesis, rationale=hypothesis.rationale + " Adversarial amendment.").fingerprint != hypothesis.fingerprint
    assert replace(REGISTRY, drivers=REGISTRY.drivers[::-1], hypotheses=REGISTRY.hypotheses[::-1]).fingerprint == REGISTRY.fingerprint
    with pytest.raises(FrozenInstanceError):
        hypothesis.rationale = "changed"


@pytest.mark.parametrize("attack", ["wrong_hash", "wrong_instrument", "timeframe", "duplicate_time", "naive", "spoof"])
def test_local_payload_and_synthetic_spoofing_attacks(attack):
    payload = deepcopy(cases()["gold_complete"])
    if attack == "wrong_hash":
        acquisition = receipt(payload)
        payload["candles"][0]["volume"] += 1
    elif attack == "wrong_instrument":
        payload["instrument"] = "SYNTH_XAG"
        acquisition = replace(receipt(payload), instrument=receipt(cases()["gold_complete"]).instrument)
    elif attack == "timeframe":
        acquisition = replace(receipt(payload), frequency=Frequency.M15)
    elif attack == "duplicate_time":
        second = deepcopy(payload["candles"][0])
        second["time"] = "2025-01-03T12:55:00+01:00"
        payload["candles"].append(second)
        acquisition = receipt(payload)
    elif attack == "naive":
        payload["candles"][0]["time"] = "2025-01-03T11:55:00"
        acquisition = receipt(payload)
    else:
        acquisition = replace(receipt(payload), evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION)
    assert isinstance(map_candles(payload, acquisition), ProviderFailure)


def test_local_store_path_mtime_and_separator_independence(tmp_path):
    payload = cases()["gold_complete"]
    acquisition = receipt(payload)
    results = []
    for name in ("one", "two"):
        root = tmp_path / name
        root.mkdir()
        store = LocalCandleStore(str(root).replace("\\", "/"), {})
        path = store.path_for(acquisition)
        path.parent.mkdir(parents=True)
        path.write_bytes(canonical_json_bytes(payload))
        os.utime(path, (100, 100))
        results.append(store.load(acquisition)[0].fingerprint)
    assert results[0] == results[1]
    with pytest.raises(ValueError):
        LocalCandleStore("../private", {})
    escaped = replace(acquisition, provenance=replace(acquisition.provenance, provider_symbol="../../.env"))
    assert isinstance(LocalCandleStore(tmp_path, {}).load(escaped), ProviderFailure)


def test_r9_boundaries_idempotence_isolation_and_immutability():
    base = state()
    result = _regime(0)
    attached = attach_regime(base, result=result)
    assert attach_regime(attached, result=result) is attached
    assert get_context(base) is None
    with pytest.raises(ValueError):
        MarketState(base.candle, {FEATURE_KEY: from_regime(_regime(1))})
    with pytest.raises(ValueError):
        attach_regime(attached, result=_regime(0, usd=RelationshipState.DIVERGENT))
    with pytest.raises(TypeError):
        attached.features[FEATURE_KEY] = None
    with pytest.raises(FrozenInstanceError):
        get_context(attached).state = "COHERENT"
    before = get_context(attached).fingerprint
    evidence = dict(result.evidence_support)
    evidence["eligible_channels"] = 999
    assert get_context(attached).fingerprint == before
    assert not {"order", "size", "stop", "target", "signal", "rank", "risk"} & {f.name for f in fields(get_context(attached))}


def test_r10_every_prefix_future_order_and_replay_conflicts():
    long_spec, long_rows, long_base = corpus()
    long = replay(specification=long_spec, observations=long_rows, base_market_state=long_base)
    for count in (2, 6, 10):
        spec, rows, base = corpus(count=count)
        short = replay(specification=spec, observations=rows, base_market_state=base)
        assert short.snapshot_fingerprints == long.snapshot_fingerprints[:count]
        for field in ("feature_fingerprints", "association_fingerprints", "relationship_fingerprints",
                      "channel_fingerprints", "regime_fingerprints", "stage_statuses"):
            assert getattr(short, field) == tuple(r for r in getattr(long, field) if r[0] <= short.as_of)
        assert _identity(replay(specification=spec, observations=long_rows[::-1], base_market_state=base)) == _identity(short)


def test_offline_fresh_process_environment_and_import_order(tmp_path):
    spec, rows, base = corpus()
    expected = replay(specification=spec, observations=rows, base_market_state=base).fingerprint
    code = """
import sys, socket, pathlib, datetime, importlib, os
import pytest
def denied(*args, **kwargs):
    raise AssertionError('external dependency')
socket.socket = denied
socket.create_connection = denied
for name in os.environ['R11_IMPORTS'].split(','):
    importlib.import_module(name)
from tests.test_ragnatela_r10 import corpus
from ragnatela.replay import replay
s, o, b = corpus()
pathlib.Path.read_bytes = denied
pathlib.Path.read_text = denied
class NoClock(datetime.datetime):
    now = utcnow = classmethod(denied)
datetime.datetime = NoClock
print(replay(specification=s, observations=o, base_market_state=b).fingerprint)
"""
    modules = ("ragnatela.state", "ragnatela.market_state",
               "ragnatela.canonical", "ragnatela.replay")
    for index, order in enumerate((modules, modules[::-1])):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED=str(index + 1),
                   RAGNATELA_DATA_ROOT=str(tmp_path / str(index)), TZ="UTC" if index else "Pacific/Auckland",
                   R11_IMPORTS=",".join(order))
        assert subprocess.check_output([sys.executable, "-B", "-c", code], env=env, text=True).strip() == expected


def test_decimal_traps_exponent_bounds_and_rounding_are_runtime_noise():
    snapshots = timed_rows(("100", "103", "109", "113", "127", "131"))
    targets, drivers = metal_features((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    expected_feature = calc(snapshots, K.Z_SCORE, 5).fingerprint
    expected_association = association(targets, drivers).fingerprint
    with localcontext() as ctx:
        ctx.prec = 8
        ctx.rounding = ROUND_DOWN
        ctx.Emin, ctx.Emax = -4, 4
        ctx.traps[Inexact] = True
        assert calc(snapshots, K.Z_SCORE, 5).fingerprint == expected_feature
        assert association(targets, drivers).fingerprint == expected_association


def test_r9_decimal_serialization_preserves_exact_values_and_signed_zero():
    base = state()
    a = replace(base, features={"DECIMAL": Decimal("1.1234567890123456789012345678901234")})
    b = replace(base, features={"DECIMAL": Decimal("1.1234567890123456789012345678901235")})
    expected = market_state_fingerprint(a)
    assert expected != market_state_fingerprint(b)
    with localcontext() as ctx:
        ctx.prec = 6
        assert market_state_fingerprint(a) == expected
    assert market_state_bytes(replace(base, features={"D": Decimal("-0")})) == \
           market_state_bytes(replace(base, features={"D": Decimal("0.00")}))
    for value in (Decimal("NaN"), Decimal("Infinity")):
        with pytest.raises(ValueError):
            market_state_bytes(replace(base, features={"D": value}))


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_r9_attachment_microsecond_cutoff(offset):
    result = _regime(0)
    handoff = from_regime(result)
    at = datetime.fromisoformat(handoff.as_of.replace("Z", "+00:00"))
    base = state(at=at + timedelta(microseconds=offset))
    if offset < 0:
        with pytest.raises(ValueError):
            attach_regime(base, result=result)
    else:
        assert get_context(attach_regime(base, result=result)) == handoff


def test_local_store_missing_malformed_oversized_and_escape(tmp_path, monkeypatch):
    acquisition = receipt(cases()["gold_complete"])
    assert LocalCandleStore(environment={}).load(acquisition).code is ProviderFailureCode.SOURCE_UNAVAILABLE
    store = LocalCandleStore(tmp_path, {})
    path = store.path_for(acquisition)
    assert store.load(acquisition).code is ProviderFailureCode.SOURCE_UNAVAILABLE
    path.parent.mkdir(parents=True)
    for raw in (b'not-json', b'\xff', b' ' * 2_000_001):
        path.write_bytes(raw)
        assert store.load(acquisition).code is ProviderFailureCode.CONFLICT
    path.write_bytes(canonical_json_bytes(cases()["gold_complete"]))
    original_resolve = Path.resolve
    def escaped_resolution(value, *args, **kwargs):
        return tmp_path.parent / "outside.json" if value == path else original_resolve(value, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", escaped_resolution)
    assert store.load(acquisition).reason_code == "LOCAL_PATH_ESCAPES_ROOT"


def test_foreign_attachment_cannot_mutate_ragnatela_or_vice_versa():
    base = state()
    foreign_key = "FOREIGN_INTELLIGENCE"
    foreign_value = ("opaque", "read-only")
    regime = _regime(0)
    r_only = attach_regime(base, result=regime)
    foreign_only = MarketState(base.candle, {**base.features, foreign_key: foreign_value})
    ab = MarketState(r_only.candle, {foreign_key: foreign_value, **r_only.features})
    ba = attach_regime(foreign_only, result=regime)
    assert market_state_bytes(ab) == market_state_bytes(ba)
    assert ab.features[foreign_key] == foreign_only.features[foreign_key]
    assert get_context(ab).fingerprint == get_context(r_only).fingerprint
    assert get_context(foreign_only) is None and foreign_key not in r_only.features
    with pytest.raises(TypeError):
        ab.features[foreign_key] = None
    with pytest.raises(FrozenInstanceError):
        get_context(ab).coverage = (2, 2)


def test_all_existing_strategy_consumers_ignore_ragnatela_authority():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "strategies").exists()
    assert not (root / "nverse").exists()
    assert not (root / "execution").exists()


def test_ragnatela_objects_have_no_trade_creation_contract():
    spec, rows, base = corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    for value in (rows[0], result, result.regime, get_context(result.market_state)):
        assert not hasattr(value, "create_trade")
        assert not hasattr(value, "submit_order")


def test_runtime_dependency_and_consumer_source_boundaries():
    import ast
    repo = Path(__file__).resolve().parents[1]
    banned = {"spectral", "belial", "nverse", "requests", "httpx", "urllib", "socket"}
    for path in (repo / "src" / "ragnatela").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = {node.module.split(".")[0] for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom) and node.module}
        imports |= {name.name.split(".")[0] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for name in node.names}
        if path.name == "scoped_resources.py":
            # The existing read-only WSGI listener may import only the OS bind flags.
            # Keep all socket construction, client operations and provider imports banned here.
            socket_imports = [node for node in ast.walk(tree)
                              if isinstance(node, ast.ImportFrom) and node.module == "socket"]
            assert len(socket_imports) == 1
            assert {name.name for name in socket_imports[0].names} == {"SO_EXCLUSIVEADDRUSE", "SOL_SOCKET"}
            assert not any(isinstance(node, ast.Import) and any(name.name == "socket" for name in node.names)
                           for node in ast.walk(tree))
            imports.remove("socket")
        assert not imports & banned, path.name


def test_r6_material_boundary_does_not_round_into_confirmation():
    r5, target, driver = _case((1, 2, 1, 2, 1, 3), (1, 2, 1, 2, 1, 3))
    target = replace(target, value=Decimal("0.9999999999999999999999999999999999"))
    spec = RelationshipSpec("XAG_CONFIRMATION", Horizon.INTRADAY)
    expected = analyze_relationship(specification=spec, association=r5, target_move=target, driver_move=driver)
    assert expected.observation_state is RelationshipState.NON_CONFIRMING
    with localcontext() as ctx:
        ctx.prec = 6
        actual = analyze_relationship(specification=spec, association=r5, target_move=target, driver_move=driver)
        assert actual.observation_state is RelationshipState.NON_CONFIRMING
        assert actual.fingerprint == expected.fingerprint
