"""V7 contract qualification. All peer traffic is synthetic or verified loopback."""

from __future__ import annotations

import http.client
import json
import os
import ssl
import subprocess
import sys
import threading
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from ragnatela import r6_5_1_runner as runner
from ragnatela import r6_5_deadline as guard
from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.live_providers import (
    HttpsConnectionPolicy,
    PersistentReadOnlyHttpsTransport,
    ReadOnlyHttpsTransport,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_service import CollectorService
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import CollectorOwnership, OwnershipLostError
from ragnatela.process_conflicts import ProcessClassification
from ragnatela.process_conflicts_v4 import RuntimeIdentity
from ragnatela.process_conflicts_v5 import R655_V7_COMMAND, classify_conflicts_v5
from ragnatela.r6_5_live_ab import R65_ALLOWED_PATHS, R65_PROVIDER_ID, R65_QUERY, AuthorizationError
from tests.test_r6_5_3_launch_chain import BASE, LAUNCHER, NOW, PY, SHELL, record
from tests.test_r6_5_4_host_identity import _discover
from tests.test_r6_5_5_deadline import T0, Clock, Response, local_certificate

A, B = HttpsConnectionPolicy.PER_REQUEST, HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
PATH = R65_ALLOWED_PATHS[0]
v7_certificate = local_certificate


@pytest.fixture(params=[A, B], ids=["per_request", "persistent"])
def policy(request):
    return request.param


def entries(path):
    return [json.loads(row) for row in path.read_bytes().splitlines()]


@pytest.fixture
def observed(record_property):
    def save(**evidence):
        record_property("observed_disposition", json.dumps(evidence, sort_keys=True, default=str))

    return save


class Wire:
    def __init__(self, monkeypatch):
        self.clock = Clock()
        self.events = []
        self.sends = []
        self.tcp_delay = self.tls_delay = 0.0
        self.stop = False
        self.in_send = None
        self.on_response = None
        self.action = []
        self.status, self.payload, self.close_after = 200, b'{"candles":[]}', False
        self.hook = None
        self.sockets = []
        self.policy_by_connection = {}
        monkeypatch.setattr(http.client.HTTPConnection, "connect", lambda conn: self.tcp(conn))
        monkeypatch.setattr(http.client.HTTPSConnection, "connect", lambda conn: self.legacy_connect(conn))
        monkeypatch.setattr(ssl.SSLContext, "wrap_socket", lambda ctx, sock, **kw: self.tls(ctx, sock, **kw))
        monkeypatch.setattr(http.client.HTTPSConnection, "getresponse", lambda conn: self.response(conn))

    def tcp(self, conn):
        self.events.append(("TCP", self.clock()))
        self.clock.sleep(self.tcp_delay)
        conn.sock = FakeSocket(self, self.policy_by_connection.get(conn), conn.timeout)
        self.sockets.append(conn.sock)

    def legacy_connect(self, conn):
        self.tcp(conn)
        self.tls(None, conn.sock, server_hostname=conn.host)

    def tls(self, _ctx, sock, *, server_hostname):
        assert server_hostname in {"fixture.invalid", "api-fxpractice.oanda.com"}
        self.events.append(("TLS", self.clock()))
        self.clock.sleep(self.tls_delay)
        return sock

    def response(self, conn):
        if self.on_response is not None:
            self.on_response()
        conn._HTTPConnection__state = http.client._CS_IDLE
        return Response(self.status, self.payload, self.close_after)


class FakeSocket:
    def __init__(self, wire, policy, timeout):
        self.wire, self.policy, self.timeout = wire, policy, timeout
        self.closed = False

    def gettimeout(self):
        return self.timeout

    def settimeout(self, value):
        self.timeout = value

    def setblocking(self, value):
        assert value is False
        if self.wire.hook is not None:
            self.wire.hook()

    def send(self, data):
        if self.wire.in_send is not None:
            self.wire.in_send(self.policy)
        self.wire.sends.append((self.wire.clock(), bytes(data)))
        action = self.wire.action.pop(0) if self.wire.action else len(data)
        if isinstance(action, BaseException):
            raise action
        if callable(action):
            return action(data)
        return action

    def close(self):
        self.closed = True
        self.wire.events.append(("SOCKET_CLOSE", self.wire.clock()))


def fake_transport(tmp_path, monkeypatch, policy):
    wire = Wire(monkeypatch)
    window = guard.TransmissionDeadline(1800.0, wire.clock, stop_requested=lambda: wire.stop)
    journal = guard.HardDeadlineBudget(tmp_path / "get.jsonl", window, binding="isolated-test", v7=True)
    transport = make_transport(policy, journal, "fixture.invalid")
    return wire, journal, transport


def make_transport(policy, journal, host):
    cls = PersistentReadOnlyHttpsTransport if policy is B else ReadOnlyHttpsTransport
    delegate = cls("SYNTHETIC", host, frozenset(R65_ALLOWED_PATHS))
    transport = guard.HardDeadlineTransport(delegate, policy=policy, budget=journal)
    delegate.connection_factory = transport.connection
    return transport


def request(transport):
    return transport.get(PATH, R65_QUERY, endpoint_class="TEST")


@pytest.mark.parametrize("instant", [0.0, 900.0, 1799.75])
def test_v7_open_midpoint_last_fraction(tmp_path, monkeypatch, policy, instant, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.clock.tick = instant
    assert request(transport) == (wire.payload, 200)
    assert [at for at, _ in wire.sends] == [instant]
    assert [r["kind"] for r in entries(journal.path)] == ["header", "RESERVED", "WRITTEN"]
    observed(first_write=wire.sends[0][0], **journal.summary())
    transport.close()


@pytest.mark.parametrize("stage", ["tcp", "tls", "journal", "recreate", "exact"])
def test_v7_definite_non_send(tmp_path, monkeypatch, policy, stage, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.close_after = True
    if stage == "recreate":
        request(transport)
    before = len(wire.sends)
    wire.clock.tick = 1799.75
    if stage in {"tcp", "recreate"}:
        wire.tcp_delay = 0.5
    if stage == "tls":
        wire.tls_delay = 0.5
    if stage == "exact":
        wire.hook = lambda: setattr(wire.clock, "tick", 1800.0)
    if stage == "journal":
        append = journal._append

        def delayed(row, **options):
            append(row, **options)
            if row["kind"] == "RESERVED":
                wire.clock.sleep(0.5)

        monkeypatch.setattr(journal, "_append", delayed)
    with pytest.raises(guard.DeadlineReached):
        request(transport)
    assert len(wire.sends) == journal.used == before
    assert entries(journal.path)[-1]["kind"] == "NOT_SENT"
    if stage in {"tcp", "recreate"}:
        assert wire.events.count(("TLS", 1800.25)) == 0
    if stage == "journal":
        assert not wire.events
    assert all(sock.closed for sock in wire.sockets)
    observed(stage=stage, events=wire.events, terminal=entries(journal.path)[-1], **journal.summary())


@pytest.mark.parametrize(
    ("fault", "cause", "calls"),
    [
        ("precheck_race", "DeadlineReached", 1),
        ("native_return_late", "DeadlineReached", 1),
        ("partial_crosses", "DeadlineReached", 1),
        ("partial_then_reset", "ConnectionResetError", 2),
        ("readiness", "DeadlineReached", 1),
        ("eof", "SSLEOFError", 1),
        ("reset", "ConnectionResetError", 1),
        ("exception", "RuntimeError", 1),
        ("owner", "OwnerStop", 1),
    ],
)
def test_v7_uncertainty_stops_without_replay(tmp_path, monkeypatch, policy, fault, cause, calls, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.clock.tick = 1799.75

    def late(data):
        wire.clock.sleep(0.5)
        return 7 if fault == "partial_crosses" else len(data)

    if fault == "precheck_race":
        wire.in_send = lambda _: wire.clock.sleep(0.5)
    elif fault in {"native_return_late", "partial_crosses"}:
        wire.action = [late]
    elif fault == "partial_then_reset":
        wire.action = [7, ConnectionResetError("synthetic")]
    elif fault == "readiness":
        wire.action = [ssl.SSLWantWriteError()]

        def wait(*args):
            assert 0 < args[-1] <= 0.25
            wire.clock.sleep(0.5)
            return [], [], []

        monkeypatch.setattr(guard.select, "select", wait)
    elif fault == "owner":
        wire.in_send = lambda _: setattr(wire, "stop", True)
    else:
        kind = {"eof": ssl.SSLEOFError, "reset": ConnectionResetError, "exception": RuntimeError}[fault]
        wire.action = [kind("synthetic")]
    with pytest.raises(guard.TransmissionUncertain):
        request(transport)
    terminal = entries(journal.path)[-1]
    assert terminal["kind"] == "TRANSMISSION_UNCERTAIN" and terminal["cause"] == cause
    assert terminal["write_calls"] == calls and journal.used == 1 and len(wire.sends) == calls
    # Even an in-window direct caller cannot reopen admission from a charged uncertain state.
    wire.clock.tick, wire.stop = 1799.75, False
    with pytest.raises(guard.TransmissionUncertain):
        request(transport)
    assert journal.used == 1 and len(wire.sends) == calls
    assert all(sock.closed for sock in wire.sockets)
    observed(fault=fault, terminal=terminal, write_ticks=[at for at, _ in wire.sends], **journal.summary())


def test_v7_partial_continues_before_cutoff(tmp_path, monkeypatch, policy, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.action = [7]
    assert request(transport)[1] == 200
    assert len(wire.sends) == 2
    assert wire.sends[1][1] == wire.sends[0][1][7:]
    final = entries(journal.path)[-1]
    assert final["kind"] == "WRITTEN" and final["write_calls"] == 2
    assert final["confirmed_bytes"] == len(wire.sends[0][1]) and journal.used == 1
    observed(terminal=final, **journal.summary())
    transport.close()


@pytest.mark.parametrize("close_after", [False, True], ids=["reuse", "recreate"])
def test_v7_near_cutoff_connection_lifecycle(tmp_path, monkeypatch, policy, close_after, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.close_after = close_after
    assert request(transport)[1] == 200
    wire.clock.tick = 1799.75
    assert request(transport)[1] == 200
    connects = sum(kind == "TCP" for kind, _ in wire.events)
    assert connects == (2 if policy is A or close_after else 1)
    assert len(wire.sends) == journal.used == 2
    transport.close()
    assert all(sock.closed for sock in wire.sockets)
    observed(events=wire.events, connections=connects, **journal.summary())


def test_v7_charge_480_and_refuse_481_before_transport(tmp_path, monkeypatch, policy, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    assert [request(transport)[1] for _ in range(480)] == [200] * 480
    with pytest.raises(guard.DeadlineBudgetExhausted):
        request(transport)
    assert entries(journal.path)[-1]["sequence"] == journal.used == len(wire.sends) == 480
    assert all(frame.startswith(b"GET ") and frame.count(b"GET ") == 1 for _, frame in wire.sends)
    assert sum(kind == "TCP" for kind, _ in wire.events) == (480 if policy is A else 1)
    observed(rejected="DeadlineBudgetExhausted", sends=len(wire.sends), **journal.summary())
    transport.close()


def test_v7_http_failure_preserves_written_charge_retry_cannot_cross(tmp_path, monkeypatch, policy, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    wire.clock.tick, wire.status = 1799.5, 503
    sleeps = []

    class Provider:
        provider_id = "SYNTHETIC"
        minimum_interval_seconds = 0
        begin_collection_attempt = staticmethod(transport.begin_collection_attempt)
        drain_request_ledger = staticmethod(transport.drain_request_ledger)

        def collect(self, **kwargs):
            request(transport)

    def sleep(delay):
        sleeps.append(delay)
        wire.clock.sleep(delay)

    provider = Provider()
    service = CollectorService(
        ObservatoryConfig(state_root=tmp_path), (provider,), clock=wire.clock.utc, sleeper=sleep
    )
    with ObservatoryStore(tmp_path / "retry.db") as store:
        result = service.collect_provider(store, provider, as_of=wire.clock.utc())
        rows = store.provider_requests()
    assert result["non_retryable_failure"] == "DeadlineReached"
    assert len(rows) == 1 and rows[0]["status_code"] == 503
    assert rows[0]["details"]["failure_class"] == "UPSTREAM_GATEWAY_HTTP_STATUS"
    assert sleeps == [1.0] and len(wire.sends) == journal.used == 1
    assert entries(journal.path)[-1]["kind"] == "WRITTEN"
    observed(result=result, status=rows[0]["status_code"], sleeps=sleeps, **journal.summary())
    transport.close()


def test_v7_failed_write_confirmation_never_allows_response_or_retry(tmp_path, monkeypatch, policy, observed):
    wire, journal, transport = fake_transport(tmp_path, monkeypatch, policy)
    append = journal._append
    calls = []

    def append_failed(row, **kwargs):
        if row["kind"] == "WRITTEN":
            journal._failed = True
            raise guard.DeadlineJournalError("synthetic terminal fsync failure")
        append(row, **kwargs)

    monkeypatch.setattr(journal, "_append", append_failed)
    wire.on_response = lambda: calls.append("RESPONSE")
    with pytest.raises(guard.DeadlineJournalError):
        request(transport)
    assert not calls and len(wire.sends) == 1 and journal.used == 1
    assert entries(journal.path)[-1]["kind"] == "RESERVED"
    with pytest.raises(guard.DeadlineJournalError):
        request(transport)
    with pytest.raises(guard.DeadlineJournalError):
        journal.anchor()
    observed(responses=calls, durable_state="RESERVED", **journal.summary())


@pytest.mark.parametrize("phase", ["reservation", "write_entry", "write_complete"])
def test_v7_abrupt_child_exit_preserves_charges(tmp_path, policy, phase, observed):
    path = tmp_path / "crash.jsonl"
    code = r"""
import os, ssl, sys
from contextvars import ContextVar
from pathlib import Path
from ragnatela.live_providers import HttpsConnectionPolicy
from ragnatela.r6_5_deadline import HardDeadlineBudget, TransmissionDeadline, V7DeadlineHTTPSConnection
from ragnatela.r6_5_live_ab import R65_ALLOWED_PATHS

path, phase, policy = sys.argv[1:]
deadline = TransmissionDeadline(1800.0, lambda: 10.0)
budget = HardDeadlineBudget(Path(path), deadline, binding="abrupt-child", v7=True)
attempt = budget.reserve(HttpsConnectionPolicy(policy), R65_ALLOWED_PATHS[0], 0)
if phase == "reservation":
    os._exit(73)

class Fake:
    def send(self, data):
        if phase == "write_entry":
            os._exit(73)
        return len(data)

connection = V7DeadlineHTTPSConnection(
    "fixture.invalid", 10, scope=ContextVar("offline"), deadline=deadline,
    context=ssl.create_default_context(), budget=budget,
)
connection._write_headers(Fake(), b"GET simulated\r\n\r\n", attempt)
os._exit(73)
"""
    env = {**os.environ, "PYTHONPATH": str(Path(guard.__file__).resolve().parents[1])}
    child = subprocess.run(  # nosec B603 - independent offline crash fixture, no sockets
        [sys.executable, "-B", "-c", code, str(path), phase, policy.value],
        env=env,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert child.returncode == 73, child.stderr.decode(errors="replace")
    restored = guard.HardDeadlineBudget(
        path, guard.TransmissionDeadline(1800, lambda: 10.0), binding="abrupt-child", restore=True, v7=True
    )
    disposition = entries(path)[-1]["kind"]
    assert restored.used == 1
    if phase == "write_complete":
        assert disposition == "WRITTEN" and restored.summary()["confirmed_http_writes"] == 1
    else:
        assert disposition == "RESERVED" and restored.summary()["uncertain_or_unresolved_writes"] == 1
        with pytest.raises(guard.TransmissionUncertain):
            restored.reserve(policy, PATH, 0)
    observed(exit=child.returncode, phase=phase, disposition=disposition, **restored.summary())


class Abrupt(BaseException):
    """A synthetic interruption for lifecycle tests, not an OS process exit."""


def offline_runner(tmp_path, monkeypatch, *, protocol=runner.R655V7Protocol):
    wire = Wire(monkeypatch)
    state, evidence = (tmp_path / d for d in ("state", "evidence"))
    proto = protocol("1" * 40, "2" * 40)
    binding = {"run_id": "OFFLINE-V7-CLOSURE-TEST", "state_root": state, "evidence_root": evidence}
    draft = runner.authorization_draft(protocol=proto, **binding)
    options = SimpleNamespace(receipt=draft)
    credentials = []
    audit = []
    factory = runner._v6_provider

    def provider(material, policy, budget, clock):
        value = factory(material, policy, budget, clock)
        wrapper = value.transport

        def connection(host, timeout):
            conn = wrapper.connection(host, timeout)
            wire.policy_by_connection[conn] = policy
            return conn

        wrapper.transport.connection_factory = connection
        return value

    def audit_v5(_run, _root, *, expected_command):
        audit.append(expected_command)
        return (), {"attempts": ("SYNTHETIC",)}

    def credential():
        credentials.append("FIXTURE_VALUE_USED")
        return SecretMaterial(CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "offline-only")

    monkeypatch.setattr(runner, "_v6_provider", provider)
    monkeypatch.setattr(runner, "_windows_boot_marker", lambda: "test-boot")
    monkeypatch.setattr(runner, "audit_conflicts_v5", audit_v5)
    # No credential manager or /keys are touched. This temporary receipt is
    # valid only for placeholder Git identities and isolated fixture roots.
    approved = {**draft, "decision": "AUTHORIZED", "approved_timestamp": T0.isoformat()}
    receipt_path = tmp_path / "fixture-receipt.json"
    receipt_path.write_text(json.dumps(approved), encoding="utf-8")

    def run(**changes):
        args = dict(
            **binding,
            receipt_path=receipt_path,
            repository_root=tmp_path,
            candidate_commit=proto.candidate_commit,
            candidate_tree=proto.candidate_tree,
            utc_clock=lambda: T0 + timedelta(seconds=wire.clock.utc_adjust),
            monotonic=wire.clock,
            sleeper=wire.clock.sleep,
            protocol_type=protocol,
            candidate_verifier=lambda *_: None,
            clock_probe=lambda: runner.ClockEvidence(True, 0.0, "synthetic"),
            credential_loader=credential,
        )
        return runner.run_live_ab(**(args | changes))

    return SimpleNamespace(
        run=run,
        wire=wire,
        state=state,
        evidence=evidence,
        credentials=credentials,
        audit=audit,
        proto=proto,
        options=options,
        receipt_path=receipt_path,
    )


@pytest.mark.parametrize("version", [6, 7])
@pytest.mark.parametrize("target", [A, B], ids=["stop_in_per_request", "stop_in_persistent"])
def test_shutdown_recorder_proves_v6_mismatch_and_v7_order(tmp_path, monkeypatch, version, target, observed):
    run = offline_runner(
        tmp_path, monkeypatch, protocol=runner.R655Protocol if version == 6 else runner.R655V7Protocol
    )
    events = []
    actions = {
        "close": CollectorService.close,
        "release": CollectorOwnership.release,
        "heartbeat": ObservatoryStore.heartbeat,
    }
    original_save = runner._write_json_atomic
    original_tx = ObservatoryStore.transaction

    @contextmanager
    def transaction(store):
        with original_tx(store) as conn:
            yield conn
        events.append("DB_COMMIT")

    def close(service):
        actions["close"](service)
        events.append("CLOSE")

    def release(owner):
        assert actions["release"](owner)
        events.append("RELEASE")
        return True

    def heartbeat(store, **fields):
        actions["heartbeat"](store, **fields)
        events.append(fields["state"])

    def save(path, payload):
        original_save(path, payload)
        if path.name == "operational-final.json":
            events.append("FENCED_FINAL")
        if path.name == "checkpoint.json" and payload["state"] == "STOPPED":
            events.append("STOPPED_CHECKPOINT")

    monkeypatch.setattr(CollectorService, "close", close)
    monkeypatch.setattr(CollectorOwnership, "release", release)
    monkeypatch.setattr(ObservatoryStore, "heartbeat", heartbeat)
    monkeypatch.setattr(ObservatoryStore, "transaction", transaction)
    monkeypatch.setattr(runner, "_write_json_atomic", save)

    def interrupt(arm):
        if arm is target:
            if version == 6:
                run.wire.clock.tick = 1800.25
            else:
                (run.state / "collector.stop").touch()

    run.wire.in_send = interrupt
    result = run.run()
    assert result["stop_reason"] == "TransmissionUncertain"
    assert result["final_verification"]["ownership_state"] == "RELEASED"
    assert events.count("CLOSE") == 2
    if version == 6:
        assert events.index("STOPPED") < events.index("RELEASE") < events.index("CLOSE")
    else:
        assert run.audit == [R655_V7_COMMAND]
        final, stopped, released = (events.index(e) for e in ("FENCED_FINAL", "STOPPED", "RELEASE"))
        assert max(i for i, e in enumerate(events) if e == "CLOSE") < final < stopped < released
        assert events.count("STOPPED_CHECKPOINT") == 1
        assert stopped < events.index("STOPPED_CHECKPOINT") < released
        assert "DB_COMMIT" not in events[released + 1 :]
        assert all(sock.closed for sock in run.wire.sockets)
        # A successful earlier A arm with an empty observation batch can set a cursor;
        # the uncertain arm must not advance it or emit any observations.
        with ObservatoryStore.open_read_only(run.state / "ragnatela.sqlite3") as store:
            count = store.connection.execute("SELECT count(*) FROM observations").fetchone()[0]
            cursor = store.get_cursor(R65_PROVIDER_ID)
            assert count == 0
            assert cursor is None if target is A else json.loads(cursor)["latest"] == {}
            assert store.provider_requests()[-1]["details"]["failure_class"] == "TransmissionUncertain"
        row = entries(run.evidence / "get-budget.jsonl")[-1]
        assert row["kind"] == "TRANSMISSION_UNCERTAIN" and row["cause"] == "OwnerStop"
        manifest = json.loads((run.evidence / "evidence-manifest.json").read_bytes())
        assert len(manifest["files"]) == 6
        assert all(sha256(Path(p).read_bytes()).hexdigest() == h for p, h in manifest["files"].items())
        assert not any(p.endswith(".sqlite3") for p in manifest["files"])
        with pytest.raises(AuthorizationError, match="stopped"):
            run.run(resume=True)
    observed(events=events, version=version, stop_reason=result["stop_reason"], sent=len(run.wire.sends))


def test_v7_deadline_clips_backoff_without_new_attempt(tmp_path, monkeypatch, observed):
    run = offline_runner(tmp_path, monkeypatch)
    run.wire.status = 503
    run.wire.on_response = lambda: setattr(run.wire.clock, "tick", 1799.75)
    delays = []

    def sleeper(seconds):
        delays.append(seconds)
        run.wire.clock.sleep(seconds)

    result = run.run(sleeper=sleeper)
    assert delays == [0.25] and result["stop_reason"] == "IMMUTABLE_DEADLINE"
    assert len(run.wire.sends) == result["confirmed_http_writes"] == 1
    assert len(result["completed_arms"]) == 1 and result["monotonic_elapsed_seconds"] == 1800
    observed(backoff=delays, charges=result["conservatively_charged_gets"], stop_reason=result["stop_reason"])


def test_v7_arm_intent_sync_crossing_allows_no_collection_admission(tmp_path, monkeypatch, observed):
    run = offline_runner(tmp_path, monkeypatch)
    save = runner._write_json_atomic

    def sync_past_deadline(path, payload):
        save(path, payload)
        if path.name == "checkpoint.json" and payload.get("state") == "RUNNING":
            run.wire.clock.tick = 1800.0

    monkeypatch.setattr(runner, "_write_json_atomic", sync_past_deadline)
    result = run.run()
    with ObservatoryStore.open_read_only(run.state / "ragnatela.sqlite3") as store:
        assert store.connection.execute("SELECT count(*) FROM collection_runs").fetchone()[0] == 0
    assert not run.wire.sends and result["conservatively_charged_gets"] == 0
    assert (
        result["completed_arms"][0]["status"] == "NOT_ADMITTED"
        and result["stop_reason"] == "IMMUTABLE_DEADLINE"
    )
    observed(collection_rows=0, get_writes=0, arm_disposition=result["completed_arms"][0]["status"])


def test_v7_first_parsed_candle_not_committed_when_other_get_uncertain(tmp_path, monkeypatch, observed):
    run = offline_runner(tmp_path, monkeypatch)
    run.wire.payload = json.dumps(
        {
            "candles": [
                {
                    "complete": True,
                    "time": T0.isoformat(),
                    "mid": {"o": "20", "h": "21", "l": "19", "c": "20"},
                    "bid": {"c": "19.9"},
                    "ask": {"c": "20.1"},
                    "volume": 1,
                }
            ]
        }
    ).encode()

    def later(_policy):
        if len(run.wire.sends) == 1:
            (run.state / "collector.stop").touch()

    run.wire.in_send = later
    result = run.run()
    with ObservatoryStore.open_read_only(run.state / "ragnatela.sqlite3") as store:
        assert store.get_cursor(R65_PROVIDER_ID) is None
        assert store.connection.execute("SELECT count(*) FROM observations").fetchone()[0] == 0
        rows = store.provider_requests()
    assert rows[0]["record_count"] == 1
    assert [r["kind"] for r in entries(run.evidence / "get-budget.jsonl")][-3:] == [
        "WRITTEN",
        "RESERVED",
        "TRANSMISSION_UNCERTAIN",
    ]
    assert result["confirmed_http_writes"] == result["uncertain_or_unresolved_writes"] == 1
    observed(parsed_uncommitted=1, cursor=None, observation_commits=0, stop_reason=result["stop_reason"])


@pytest.mark.parametrize("remaining", ["confirmed", "unresolved", "tampered", "different_boot"])
def test_restart_v7_with_original_window_and_no_replay(tmp_path, monkeypatch, remaining, observed):
    run = offline_runner(tmp_path, monkeypatch)
    run.wire.on_response = lambda: (_ for _ in ()).throw(Abrupt())
    with pytest.raises(Abrupt):
        run.run()
    cp = run.evidence / "checkpoint.json"
    old = json.loads(cp.read_bytes())
    assert old["state"] == "RUNNING" and old["completed_arms"][0]["status"] == "IN_PROGRESS"
    assert not (run.evidence / "final-result.json").exists()
    path = run.evidence / "get-budget.jsonl"
    prior = entries(path)
    assert prior[-1]["kind"] == "WRITTEN"
    if remaining == "unresolved":
        journal = guard.HardDeadlineBudget(
            path,
            guard.TransmissionDeadline(1800, run.wire.clock),
            binding=prior[0]["binding"],
            restore=True,
            v7=True,
        )
        journal.reserve(A, PATH, 0)
    elif remaining == "tampered":
        # Mutate the checkpointed header prefix without changing the count. Use
        # an equally sized valid journal suffix to exercise prefix verification.
        old["journal_anchor"]["sha256"] = "0" * 64
        cp.write_text(json.dumps(old), encoding="utf-8")
    elif remaining == "different_boot":
        monkeypatch.setattr(runner, "_windows_boot_marker", lambda: "different-boot")
    run.wire.clock.tick = 12.0
    run.wire.on_response = None
    run.wire.in_send = lambda _policy: (run.state / "collector.stop").touch()
    if remaining != "confirmed":
        with pytest.raises((AuthorizationError, guard.DeadlineJournalError)):
            run.run(resume=True)
        assert run.credentials == ["FIXTURE_VALUE_USED"] and len(run.wire.sends) == 1
        observed(recovery="DENIED", cause=remaining, journal=[r["kind"] for r in entries(path)])
        return
    result = run.run(resume=True)
    latest = json.loads(cp.read_bytes())
    assert latest["monotonic_start"] == 0 and latest["monotonic_deadline"] == 1800
    assert result["completed_arms"][0]["status"] == "INTERRUPTED_NO_REPLAY"
    assert [(row["position"], row["policy"]) for row in result["completed_arms"]] == [
        (1, A.value),
        (2, B.value),
    ]
    assert len(run.wire.sends) == 2 and result["conservatively_charged_gets"] == 2
    assert result["final_verification"]["ownership_generation"] == 2
    incidents = [json.loads(file.read_bytes())["event"] for file in run.evidence.glob("incident-*.json")]
    assert sorted(incidents) == ["ABRUPT_OR_FAILED_SHUTDOWN", "PREVIOUS_ATTEMPT_ABRUPT_OR_INCOMPLETE"]
    observed(recovery="RESUMED", cutoff=latest["monotonic_deadline"], incidents=incidents, charged=2)


def test_ownership_loss_cannot_commit_or_release_successor(tmp_path, monkeypatch, observed):
    run = offline_runner(tmp_path, monkeypatch)
    config = ObservatoryConfig(state_root=run.state)
    successor = CollectorOwnership(
        config.database_path, config.lease_path, stale_seconds=120, clock=run.wire.clock.utc
    )
    denied = []

    def takeover():
        run.wire.clock.utc_adjust = 121.0
        fence = successor.acquire()
        with ObservatoryStore.open_collector(config.database_path, fence, clock=run.wire.clock.utc) as store:
            store.set_cursor("SUCCESSOR", "DEFAULT", "PRESERVED", run.wire.clock.utc())

    def release(owner):
        answer = original(owner)
        if owner is not successor:
            denied.append(answer)
        return answer

    original = CollectorOwnership.release
    run.wire.on_response = takeover
    monkeypatch.setattr(CollectorOwnership, "release", release)
    try:
        with pytest.raises(OwnershipLostError):
            run.run()
        assert denied == [False]
        with ObservatoryStore.open_read_only(config.database_path) as store:
            assert store.get_cursor("SUCCESSOR") == "PRESERVED"
            ost = store.service_status(run.proto.service_id)
            assert ost.get("state") != "STOPPED"
            assert ost["ownership"]["state"] == "ACTIVE" and ost["ownership"]["generation"] == 2
            assert not store.provider_requests()
        assert json.loads(config.lease_path.read_bytes())["generation"] == 2
        assert not (run.evidence / "operational-final.json").exists()
        assert not (run.evidence / "final-result.json").exists()
        incidents = [json.loads(p.read_bytes())["event"] for p in run.evidence.glob("incident-*.json")]
        assert incidents == ["OWNERSHIP_LOST"]
        observed(incident=incidents[0], successor_lease=2, stale_release=denied[0], stale_commits=0)
    finally:
        successor.release()


@pytest.mark.parametrize("revision", ["pending", "old"])
def test_v7_authorization_binding_before_credential_access(tmp_path, monkeypatch, revision, observed):
    run = offline_runner(tmp_path, monkeypatch)
    prior = run.options.receipt
    if revision == "old":
        prior = runner.authorization_draft(
            protocol=runner.R655Protocol("1" * 40, "2" * 40),
            run_id=prior["run_id"],
            state_root=run.state,
            evidence_root=run.evidence,
        )
        prior.update(decision="AUTHORIZED", approved_timestamp=T0.isoformat())
    run.receipt_path.write_text(json.dumps(prior), encoding="utf-8")
    with pytest.raises(AuthorizationError):
        run.run()
    assert not run.credentials and not run.state.exists() and not run.evidence.exists() and not run.wire.sends
    observed(revision=revision, credentials=run.credentials, calls=len(run.wire.sends))


def test_v7_frozen_workload_and_exact_windows_process_classification(tmp_path, observed):
    old = runner.R655Protocol("1" * 40, "2" * 40)
    new = runner.R655V7Protocol(old.candidate_commit, old.candidate_tree)
    old_payload, new_payload = old.payload(), new.payload()
    assert old.fingerprint != new.fingerprint
    frozen = set(old_payload) - {"protocol", "recovery_policy", "deadline_transmission_policy"}
    assert all(old_payload[k] == new_payload[k] for k in frozen)
    assert len(new.schedule()) == 60 and new_payload["scheduled_gets_without_retries"] == 120
    assert new_payload["maximum_total_get_attempts"] == 480
    assert new_payload["retry_delays_seconds"] == [1, 2, 4]
    assert (new_payload["circuit_failure_threshold"], new_payload["circuit_reset_seconds"]) == (5, 300)
    run_id, root = "OFFLINE-V7", tmp_path / "proof state"
    tail = (R655_V7_COMMAND, "--run-id", run_id, "--state-root", str(root))
    rows = (
        record(1, 0, SHELL, (SHELL, "-NoProfile"), age=20),
        record(2, 1, LAUNCHER, (LAUNCHER, *tail), age=4),
        record(3, 2, PY, (PY, LAUNCHER, *tail), age=3),
        record(4, 3, BASE, (BASE, LAUNCHER, *tail), age=2),
        record(5, 1, BASE, (BASE, "-m", "ragnatela", *tail), age=1),
    )
    snap, calls = _discover(rows)
    verdict = {
        row.process_id: row.classification
        for row in classify_conflicts_v5(
            run_id=run_id,
            state_root=root,
            snapshot=snap,
            current_pid=4,
            now=NOW,
            runtime=RuntimeIdentity(PY, BASE, (LAUNCHER, *tail)),
            expected_command=R655_V7_COMMAND,
        )
    }
    assert calls == ["CIM"]
    assert verdict[4] is ProcessClassification.SELF_RUNNER
    assert "COLLECTOR" in verdict[5].name and verdict[5] is not ProcessClassification.VERIFIED_NON_COLLECTOR
    observed(
        discovery="synthetic", worker=verdict[4].name, same_root_contender=verdict[5].name, frozen_gets=480
    )


@pytest.mark.parametrize("scenario", ["accept", "tls_cross", "response_cross"])
def test_v7_verified_loopback(tmp_path, policy, v7_certificate, scenario, monkeypatch, observed):
    key, cert = v7_certificate
    clock, hits, handshakes = Clock(), [], []
    clock.tick = 1799.75
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)
    client_context = ssl.create_default_context(cafile=str(cert))
    monkeypatch.setattr(ssl, "create_default_context", lambda: client_context)

    def handshake(_sock, name, _ctx):
        handshakes.append(name)
        if scenario == "tls_cross":
            clock.tick = 1800.25

    server_context.set_servername_callback(handshake)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            hits.append(self.path)
            if scenario == "response_cross":
                clock.tick = 1800.25
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            try:
                self.wfile.write(b"{}")
            except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
                pass

    budget = guard.HardDeadlineBudget(
        tmp_path / "loopback.jsonl", guard.TransmissionDeadline(1800, clock), binding="loopback", v7=True
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = server_context.wrap_socket(
            server.socket, server_side=True, do_handshake_on_connect=False
        )
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        transport = make_transport(policy, budget, f"localhost:{server.server_port}")
        try:
            if scenario == "accept":
                assert request(transport) == request(transport) == (b"{}", 200)
            else:
                with pytest.raises(guard.DeadlineReached):
                    request(transport)
        finally:
            transport.close()
            server.shutdown()
            thread.join(timeout=2)
            assert not thread.is_alive()
    expected = {"accept": 2, "tls_cross": 0, "response_cross": 1}[scenario]
    assert len(hits) == budget.summary()["confirmed_http_writes"] == expected
    assert handshakes == ["localhost"] * (2 if scenario == "accept" and policy is A else 1)
    assert entries(budget.path)[-1]["kind"] == ("NOT_SENT" if scenario == "tls_cross" else "WRITTEN")
    observed(case=scenario, loopback_gets=len(hits), handshakes=len(handshakes), **budget.summary())
