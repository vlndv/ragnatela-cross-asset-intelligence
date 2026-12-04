"""Offline MarketState observer handoff and historical compatibility."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
import subprocess
import sys

import pytest

from ragnatela.state import Candle, MarketState
from ragnatela.hypotheses import Horizon
from ragnatela.market_state import (
    FEATURE_KEY, attach_regime, context_bytes, context_from_bytes, from_regime,
    get_context, market_state_bytes, market_state_fingerprint,
)
from ragnatela.regimes import RegimeSpec, RegimeState, describe_regime
from ragnatela.relationship import RelationshipState
from tests.test_ragnatela_r8 import _at, _regime


AT = datetime.fromisoformat(_at(0).replace("Z", "+00:00"))


def state(*, at=AT, complete=True, timeframe="M5"):
    candle = Candle("XAUUSD", at - timedelta(minutes=5), timeframe, 1.0, 2.0,
                    1.0, 1.5, 0.0, "SYNTHETIC", complete=complete)
    return MarketState(candle, {"EXISTING": "retained"})


def test_historical_bytes_absence_and_attached_identity():
    base = state()
    assert get_context(base) is None
    assert market_state_bytes(base) == (
        b'{"candle":{"close":1.5,"complete":true,"high":2.0,"instrument":"XAUUSD",'
        b'"low":1.0,"open":1.0,"source":"SYNTHETIC","spread":null,"timeframe":"M5",'
        b'"timestamp":"2025-01-06T12:25:00.000000Z","volume":0.0},'
        b'"features":{"EXISTING":"retained"}}')
    assert market_state_fingerprint(base) == sha256(market_state_bytes(base)).hexdigest()
    attached = attach_regime(base, result=_regime(0))
    assert get_context(base) is None and get_context(attached).state == "COHERENT"
    assert attached.features["EXISTING"] == "retained"
    assert market_state_fingerprint(attached) != market_state_fingerprint(base)
    with pytest.raises(TypeError):
        attached.features["ALTERED"] = True


def test_exact_prior_future_direct_construction_and_conflict():
    base = state()
    current = _regime(0)
    first = attach_regime(base, result=current)
    assert attach_regime(first, result=current) is first
    assert attach_regime(base, result=current).features[FEATURE_KEY].fingerprint == get_context(first).fingerprint
    with pytest.raises(ValueError, match="conflicting"):
        attach_regime(first, result=_regime(0, usd=RelationshipState.DIVERGENT))
    assert get_context(attach_regime(state(at=AT + timedelta(minutes=5)), result=current)).as_of == _at(0)
    future = from_regime(_regime(1))
    with pytest.raises(ValueError, match="future-known"):
        attach_regime(base, result=_regime(1))
    with pytest.raises(ValueError, match="future-known"):
        MarketState(base.candle, {FEATURE_KEY: future})
    with pytest.raises(ValueError, match="reserved"):
        MarketState(base.candle, {FEATURE_KEY: "forged"})
    with pytest.raises(ValueError, match="complete"):
        attach_regime(state(complete=False), result=current)
    with pytest.raises(ValueError, match="complete"):
        attach_regime(state(timeframe="D"), result=current)


def test_insufficient_authority_and_serialization_round_trip():
    insufficient = describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY),
                                   as_of=_at(0), channels=())
    handoff = get_context(attach_regime(state(), result=insufficient))
    assert handoff.state == RegimeState.INSUFFICIENT.value
    assert handoff.coverage == (0, 2) and handoff.evidence_authority is None
    assert handoff.availability_precision is None
    assert handoff.deferred_channels and handoff.missing_channels
    assert context_from_bytes(context_bytes(handoff)) == handoff
    with pytest.raises(ValueError):
        context_from_bytes(context_bytes(handoff).replace(b'"state":"INSUFFICIENT"',
                                                         b'"state":"COHERENT"') + b" ")
    valid = get_context(attach_regime(state(), result=_regime(0)))
    assert valid.availability_precision == "DATE_LEVEL"
    assert valid.prior_date_channels == valid.stale_channels == ("RATES", "USD")
    assert valid.r7_links and valid.evidence_support
    assert context_from_bytes(context_bytes(valid)).fingerprint == valid.fingerprint


def test_foreign_sibling_feature_is_preserved_without_dependency():
    base = state()
    result = _regime(0)
    foreign_key = "FOREIGN_INTELLIGENCE"
    foreign_value = ("opaque", "read-only")
    foreign_only = MarketState(base.candle, {**base.features, foreign_key: foreign_value})
    ragnatela_only = attach_regime(base, result=result)
    both_ab = attach_regime(foreign_only, result=result)
    both_ba = MarketState(ragnatela_only.candle,
                          {foreign_key: foreign_value, **ragnatela_only.features})
    assert foreign_key not in ragnatela_only.features
    assert FEATURE_KEY not in foreign_only.features
    assert both_ab.features[foreign_key] == both_ba.features[foreign_key] == foreign_value
    assert get_context(both_ab) == get_context(both_ba)
    assert market_state_bytes(both_ab) == market_state_bytes(both_ba)
    assert market_state_fingerprint(both_ab) == market_state_fingerprint(both_ba)
    assert get_context(base) is None


def test_fresh_process_determinism():
    expected = get_context(attach_regime(state(), result=_regime(0))).fingerprint
    code = ("from tests.test_ragnatela_r9 import state; "
            "from tests.test_ragnatela_r8 import _regime; "
            "from ragnatela.market_state import attach_regime,get_context; "
            "print(get_context(attach_regime(state(),result=_regime(0))).fingerprint)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for _ in range(2):
        assert subprocess.check_output([sys.executable, "-B", "-c", code],
                                       env=env, text=True).strip() == expected


def test_reference_pre_mutation_c4_bytes_and_hash():
    candle = Candle("XAUUSD", datetime(2025, 1, 6, 12, tzinfo=timezone.utc),
                    "M5", 1.0, 2.0, 1.0, 1.5, 0.0, "SYNTHETIC")
    original = MarketState(candle, {"EXISTING": "retained"})
    assert sha256(market_state_bytes(original)).hexdigest() == (
        "11d43728bf3e26d24f4203170b872bb92d321a2807be479d252c09354eca5ec0")
