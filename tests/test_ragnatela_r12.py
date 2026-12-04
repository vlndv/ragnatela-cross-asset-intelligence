"""Compact V1 certification; all measurement/replay inputs are synthetic."""

from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal
import importlib
import json
import os
import subprocess
import sys

import pytest

from ragnatela.alignment import build_snapshot
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, ObservationStatus, SnapshotPolicy
from ragnatela.driver_registry import REGISTRY
from ragnatela.features import FeatureKind, calculate_feature
from ragnatela.hypotheses import Channel, Horizon
from ragnatela.market_state import context_bytes, context_from_bytes, get_context, market_state_fingerprint
from ragnatela.regimes import RegimeSpec, RegimeState, describe_regime
from ragnatela.relationship import RelationshipState
from ragnatela.replay import replay
from ragnatela.transmission import ChannelState, aggregate_channel
from tests.test_ragnatela_r4 import timed_rows
from tests.test_ragnatela_r7 import _synthetic_rates
from tests.test_ragnatela_r8 import _row
from tests.test_ragnatela_r10 import corpus


# Owning-module APIs, not incidental imports or internal integration hooks.
PUBLIC = {
    'contracts': 'InstrumentKind Frequency ObservationStatus AvailabilityPrecision EvidenceAuthority AvailabilityAuthority EvidenceCategory ContextQuality Instrument Provenance ScalarObservation CandleObservation TimedAgeRule PriorDateRule SnapshotPolicy SnapshotItem Snapshot Evidence Context MarketObservation',
    'acquisition': 'AcquisitionReceipt',
    'providers': 'ObservationProvider ProviderFailure ProviderFailureCode',
    'alignment': 'build_snapshot',
    'board': 'map_instrument map_release',
    'local_data': 'resolve_data_root map_instrument map_candles LocalCandleStore DATA_ROOT_ENV',
    'hypotheses': 'Channel ResearchStatus SourceStatus Relationship ExpectedSign Horizon Feasibility Driver HorizonPlan Hypothesis ResearchRegistry',
    'driver_registry': 'REGISTRY DRIVERS HYPOTHESES',
    'features': 'FeatureKind FeatureStatus Feature allowed_feature_kinds calculate_feature',
    'association': 'AssociationStatus MeasuredSign AssociationSpec AssociationPair AssociationWindow AssociationResult analyze_association',
    'relationship': 'RelationshipState RelationshipSpec RelationshipResult analyze_relationship',
    'transmission': 'ChannelState ChannelStatus ChannelSpec ChannelConflict ChannelResult aggregate_channel',
    'regimes': 'RegimeState RegimeSpec RegimeConflict RegimeTransition RegimeResult describe_regime',
    'market_state': 'RagnatelaHandoff from_regime attach_regime get_context context_bytes context_from_bytes market_state_bytes market_state_fingerprint FEATURE_KEY SCHEMA_VERSION',
    'replay': 'ReplaySpec ReplayResult replay',
}

# Pinned after the R11 exact-decimal fixes. No real provider prices are used.
FINGERPRINTS = {
    'base_market_state': '0521faf88aed0a9fc32d1104bdda00b13d7b21de9e4624e5135bcd1264745f83',
    'context': '486e87bba2090c51223ffe14d29ae3bed3a9928578b25ce99b83346ec1f11397',
    'final_market_state': 'decda86d9266296cb15019c65dbe2b912a887213837dfc61f3a3fb95a411597c',
    'instrument': '1a18c8e554aeb917c907722a1d790053749fc1282428164b2e3074aac3e40ebf',
    'observation': 'c1c68514581e22627cfe2aef11034d4630490fd0b42bba083077220e30082176',
    'policy': '95a61a7a5666ab3cfab6464a807bfc93ecadb2bd22040c8057c2ff8d6e07114a',
    'r2_last': '39d05374437dd22fae5f6adbab1519ef138b45b316d3a8bc8180eb798eee441d',
    'r4_last': '2cc4149da0fcc9e68d734ebecfd8855397df822ebef0bd62ca3826934e320fad',
    'r5_last': 'eb42e298eff6e74e413429e1ded82e88a99e3c3d5390181908e4bbc52183f6e0',
    'r6_last': '0189ca4f50d59730ccd8f68e1d38b899bca09db5b3bd31986d65a64b8dcd93b5',
    'r7_last': 'f5910d2c44a01d9f0724b2a5a21906116356452f006dcf25b024e51971672e55',
    'r8_last': 'ae62d8c5a6cd12e4c7baab16bb923afc016557afc208726dba59187c2c349c53',
    'registry': 'e9b68eb862187598a7e4742c13dfdabaed983ad980741ff1ca1809fe9004aa8a',
    'replay': '395ae2cbaa441d6ebb762bbc26d96b8e9d7b04b1d49d3f9a44b1ce8ca0b7cc4e',
    'replay_spec': '6599c4005482c7088b99849ccca4a87e648eeea58dbbd61dfde52685a944e3c8',
    'simple_return': 'b480ebdec8d223563106c77792a8387f79685fea12514c5457f391caf7267687',
}


def representative_fingerprints():
    spec, rows, base = corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    feature = calculate_feature(snapshots=timed_rows((100, 110)), instrument_id='XAUUSD',
                                kind=FeatureKind.SIMPLE_RETURN)
    return {
        'registry': REGISTRY.fingerprint, 'instrument': rows[0].instrument.fingerprint,
        'observation': rows[0].fingerprint, 'policy': spec.policy.fingerprint,
        'simple_return': feature.fingerprint, 'replay_spec': spec.fingerprint,
        'r2_last': result.snapshot_fingerprints[-1],
        'r4_last': result.feature_fingerprints[-1][2],
        'r5_last': result.association_fingerprints[-1][2],
        'r6_last': result.relationship_fingerprints[-1][2],
        'r7_last': result.channel_fingerprints[-1][2],
        'r8_last': result.regime_fingerprints[-1][2],
        'context': result.context_fingerprint,
        'base_market_state': result.base_market_state_fingerprint,
        'final_market_state': result.final_market_state_fingerprint, 'replay': result.fingerprint,
    }


def test_v1_registry_and_exact_identity_fingerprints():
    assert REGISTRY.version == '1.0.0'
    assert len(REGISTRY.drivers) == 13 and len(REGISTRY.hypotheses) == 18
    statuses = {d.driver_id: (d.channel.value, d.source_status.value, d.research_status.value)
                for d in REGISTRY.drivers}
    assert statuses == {
        'XAGUSD': ('PRECIOUS_METALS', 'HISTORICAL_REPRESENTATION', 'CORE_RESEARCH'),
        'US02Y': ('RATES', 'HISTORICAL_REPRESENTATION', 'CORE_RESEARCH'),
        'US10Y': ('RATES', 'HISTORICAL_REPRESENTATION', 'CORE_RESEARCH'),
        'US10Y_REAL': ('RATES', 'HISTORICAL_REPRESENTATION', 'CORE_RESEARCH'),
        'USD_INDEX_PROXY_FED_BROAD': ('USD', 'HISTORICAL_REPRESENTATION', 'CORE_RESEARCH'),
        'DXY': ('USD', 'DEFERRED', 'DEFERRED'),
        'US10Y2Y': ('RATES', 'DERIVED_CANDIDATE', 'CANDIDATE'),
        'US10Y_BREAKEVEN': ('INFLATION_EXPECTATIONS', 'SOURCE_CANDIDATE', 'CANDIDATE'),
        'GSR': ('PRECIOUS_METALS', 'DERIVED_CANDIDATE', 'CANDIDATE'),
        'SPX': ('RISK', 'SOURCE_CANDIDATE', 'CANDIDATE'),
        'NASDAQ': ('RISK', 'SOURCE_CANDIDATE', 'CANDIDATE'),
        'VIX': ('RISK', 'SOURCE_CANDIDATE', 'CANDIDATE'),
        'MOVE': ('RISK', 'DEFERRED', 'DEFERRED'),
    }
    assert {h.version for h in REGISTRY.hypotheses} == {'1.0.0'}
    assert representative_fingerprints() == FINGERPRINTS


def test_v1_temporal_formula_and_weakest_authority():
    rows = timed_rows((100, 110), historical=True)
    row = rows[-1].items[0].observation
    kwargs = dict(instruments=(row.instrument,), observations={'XAUUSD': (row,)}, policy=rows[-1].policy)
    early = build_snapshot(as_of=row.available_at - timedelta(microseconds=1), **kwargs)
    assert early.items[0].observation is None
    assert build_snapshot(as_of=row.available_at, **kwargs).items[0].status is ObservationStatus.FRESH
    assert build_snapshot(as_of=row.available_at, **dict(kwargs, policy=SnapshotPolicy())).items[0].observation is None
    feature = calculate_feature(snapshots=rows, instrument_id='XAUUSD', kind=FeatureKind.SIMPLE_RETURN)
    assert (feature.value, feature.unit) == (Decimal('0.1'), 'RATIO')
    assert feature.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert feature.availability_precision is AvailabilityPrecision.EXACT_TIMESTAMP
    unknown = replace(row, evidence_authority=EvidenceAuthority.UNKNOWN)
    assert build_snapshot(as_of=row.available_at, **dict(kwargs, observations={'XAUUSD': (unknown,)})).items[0].observation is None


def test_v1_conflicts_survive_neutral_regime_description():
    confirming, divergent = RelationshipState.CONFIRMING, RelationshipState.DIVERGENT
    spec, rows, at = _synthetic_rates((confirming, confirming, divergent))
    channel = aggregate_channel(specification=spec, as_of=at, relationships=rows)
    assert channel.state is ChannelState.CONFLICTING and len(channel.conflicts) == 2
    assert channel.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert channel.availability_precision is AvailabilityPrecision.DATE_LEVEL
    regime = describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY), as_of=at,
                             channels=(channel, _row(Channel.USD, 0)))
    assert regime.state is RegimeState.FRAGMENTED
    assert len(regime.r7_conflicts) == 2 and regime.coverage == (2, 2)
    assert regime.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION


def test_v1_replay_prefix_handoff_and_no_execution_authority():
    spec, rows, base = corpus()
    result = replay(specification=spec, observations=rows, base_market_state=base)
    assert result.fingerprint == replay(specification=spec, observations=rows[::-1] + rows[:1], base_market_state=base).fingerprint
    delta = timedelta(minutes=5)
    future = rows + tuple(replace(row, start_time=row.start_time + delta,
                                   event_time=row.event_time + delta, available_at=row.available_at + delta,
                                   provenance=replace(row.provenance, captured_at=row.provenance.captured_at + delta))
                          for row in rows[-2:])
    assert result.fingerprint == replay(specification=spec, observations=future, base_market_state=base).fingerprint
    assert result.regime.state is RegimeState.INSUFFICIENT and result.regime.coverage == (1, 1)
    assert result.regime.channel_configurations[0][3] == (('XAGUSD', 'CONFIRMING'),)
    context = get_context(result.market_state)
    assert get_context(base) is None and result.market_state.features.keys() == {'EXISTING', 'RAGNATELA_XAU'}
    assert market_state_fingerprint(base) == result.base_market_state_fingerprint
    assert context_from_bytes(context_bytes(context)) == context
    with pytest.raises(FrozenInstanceError):
        context.coverage = (0, 0)
    for value in (result, result.regime, context):
        assert not hasattr(value, "create_trade")
        assert not hasattr(value, "submit_order")


def test_v1_public_imports_and_fresh_offline_fingerprints(tmp_path):
    # Audit hook denies writes/mutations during all production imports and replay.
    code = '''
import importlib, json, os, pathlib, socket, sys
def denied(*args, **kwargs):
    raise AssertionError('network or filesystem mutation forbidden')
def audit(event, args):
    if event.startswith('socket.'):
        denied()
    if event == 'open':
        mode, flags = args[1], args[2]
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            denied()
    if event in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.rename', 'os.chmod', 'os.link', 'os.symlink', 'os.truncate', 'os.utime'):
        denied()
sys.addaudithook(audit)
socket.socket = socket.create_connection = denied
public = json.loads(os.environ['R12_PUBLIC'])
for module, names in public.items():
    owner = importlib.import_module('ragnatela.' + module)
    assert all(hasattr(owner, name) for name in names.split())
package = importlib.import_module('ragnatela')
assert all(hasattr(package, name) for name in package.__all__)
from tests.test_ragnatela_r12 import representative_fingerprints
pathlib.Path.read_bytes = pathlib.Path.read_text = denied
print(json.dumps(representative_fingerprints(), sort_keys=True))
'''
    for seed, public in enumerate((PUBLIC, dict(reversed(tuple(PUBLIC.items())))), 1):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONHASHSEED=str(seed),
                   TZ='UTC' if seed == 1 else 'Pacific/Auckland',
                   RAGNATELA_DATA_ROOT=str(tmp_path / str(seed)), R12_PUBLIC=json.dumps(public))
        actual = subprocess.check_output([sys.executable, '-B', '-c', code], env=env, text=True)
        assert json.loads(actual) == FINGERPRINTS
        assert not (tmp_path / str(seed)).exists()


def test_v1_r11_adversarial_contract_presence():
    # Keep the repaired boundary cases discoverable; the final gate runs all 67.
    module = importlib.import_module('tests.test_ragnatela_r11')
    assert all(callable(getattr(module, name)) for name in (
        'test_decimal_identity_is_exact_and_process_context_independent',
        'test_transition_multi_channel_order_is_canonical',
        'test_decimal_traps_exponent_bounds_and_rounding_are_runtime_noise',
        'test_r6_material_boundary_does_not_round_into_confirmation',
        'test_all_existing_strategy_consumers_ignore_ragnatela_authority',
        'test_runtime_dependency_and_consumer_source_boundaries',
    ))
