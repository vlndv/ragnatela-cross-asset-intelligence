from __future__ import annotations

import json
import shutil
import ssl
import subprocess
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from ragnatela import r6_5_1_runner as shared
from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.live_providers import (
    HttpsConnectionPolicy,
    PersistentReadOnlyHttpsTransport,
    ReadOnlyHttpsTransport,
    ReadOnlyTransportError,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_service import CollectorService
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.r6_5_4_runner import R654Protocol
from ragnatela.r6_5_5_runner import R655Protocol, authorization_draft, validate_authorization
from ragnatela.r6_5_deadline import (
    DeadlineBudgetExhausted,
    DeadlineHTTPSConnection,
    DeadlineJournalError,
    DeadlineReached,
    HardDeadlineBudget,
    HardDeadlineTransport,
    TransmissionDeadline,
    TransmissionUncertain,
)
from ragnatela.r6_5_live_ab import R65_ALLOWED_PATHS, R65_QUERY, AuthorizationError

T0 = datetime(2026, 12, 10, tzinfo=UTC)
GET_PATH = R65_ALLOWED_PATHS[0]
POLICIES = [HttpsConnectionPolicy.PER_REQUEST, HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL]


class Clock:
    tick = 0.0
    utc_adjust = 0.0

    def __call__(self):
        return self.tick

    def utc(self):
        return T0 + timedelta(seconds=self.tick + self.utc_adjust)

    def sleep(self, duration):
        self.tick += duration


class Response:
    will_close = False

    def __init__(self, status, payload, close_after):
        self.status, self.payload, self.will_close = status, payload, close_after

    def getheader(self, name):
        return str(len(self.payload)) if name == "Content-Length" else None

    def read(self, size):
        return self.payload[:size]


class SocketFixture:
    def __init__(self, env):
        self.env = env
        self.closed = False

    def gettimeout(self):
        return 10.0

    def setblocking(self, flag):
        assert flag is False
        if self.env.before_write is not None:
            self.env.before_write()

    def settimeout(self, seconds):
        assert seconds == 10.0

    def send(self, data):
        if self.env.in_write is not None:
            self.env.in_write()
        self.env.writes.append((self.env.clock(), bytes(data)))
        return self.env.write_sizes.pop(0) if self.env.write_sizes else len(data)

    def close(self):
        self.closed = True


@pytest.fixture(params=POLICIES)
def policy(request):
    return request.param


def make_fake(tmp_path, policy, monkeypatch, **updates):
    e = SimpleNamespace(
        clock=Clock(),
        setup_delay=0,
        before_write=None,
        in_write=None,
        connection_count=0,
        writes=[],
        write_sizes=[],
        status=200,
        payload=b"{}",
        close_after=False,
    )
    for key, val in updates.items():
        setattr(e, key, val)
    deadline = TransmissionDeadline(1800.0, e.clock)
    e.budget = HardDeadlineBudget(tmp_path / "journal", deadline, binding="fixture")
    constructor = (
        PersistentReadOnlyHttpsTransport
        if policy is HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
        else ReadOnlyHttpsTransport
    )
    e.delegate = constructor("SYNTHETIC", "fixture.invalid", frozenset(R65_ALLOWED_PATHS))
    e.transport = HardDeadlineTransport(e.delegate, policy=policy, budget=e.budget)
    import http.client

    def connect(conn):
        e.connection_count += 1
        e.clock.tick += e.setup_delay
        conn.sock = SocketFixture(e)

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", connect)

    def response(conn):
        conn._HTTPConnection__state = http.client._CS_IDLE
        return Response(e.status, e.payload, e.close_after)

    monkeypatch.setattr(http.client.HTTPSConnection, "getresponse", response)
    e.delegate.connection_factory = e.transport.connection
    return e


def get(e):
    return e.transport.get(GET_PATH, R65_QUERY, endpoint_class="SYNTHETIC")


@pytest.mark.parametrize("instant", [0, 900, 1799.75])
def test_initial_comfortable_and_last_fraction_before_cutoff(tmp_path, policy, monkeypatch, instant):
    e = make_fake(tmp_path, policy, monkeypatch)
    e.clock.tick = instant
    assert get(e)[1] == 200
    assert e.writes[0][0] == instant
    assert e.budget.summary()["confirmed_http_writes"] == 1


def test_tls_connect_crosses_deadline_and_does_not_send(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch, setup_delay=0.5)
    e.clock.tick = 1799.75
    with pytest.raises(DeadlineReached):
        get(e)
    assert e.connection_count == 1 and not e.writes and e.budget.used == 0
    assert e.budget.summary()["definitely_not_sent"] == 1


def test_deadline_during_reservation_sync_is_not_an_exemption(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    e.clock.tick = 1799.75
    append = e.budget._append

    def slow_persistence(event, **kw):
        append(event, **kw)
        if event["kind"] == "RESERVED":
            e.clock.tick = 1800.0

    monkeypatch.setattr(e.budget, "_append", slow_persistence)
    with pytest.raises(DeadlineReached):
        get(e)
    assert e.connection_count == 0 and not e.writes and e.budget.used == 0


def test_immediately_before_write_exact_boundary_is_closed(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    e.clock.tick = 1799.75
    e.before_write = lambda: setattr(e.clock, "tick", 1800.0)
    with pytest.raises(DeadlineReached):
        get(e)
    assert not e.writes and e.budget.summary()["definitely_not_sent"] == 1


def test_socket_call_race_is_uncertain_never_replayed(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    e.clock.tick = 1799.75
    e.in_write = lambda: setattr(e.clock, "tick", 1800.25)
    with pytest.raises(TransmissionUncertain, match="no replay"):
        get(e)
    with pytest.raises(DeadlineReached):
        get(e)
    assert [t for t, _ in e.writes] == [1800.25]  # deliberate syscall-boundary race model
    assert e.budget.used == 1
    assert e.budget.summary()["confirmed_http_writes"] == 0
    assert e.budget.summary()["uncertain_or_unresolved_writes"] == 1


def test_partial_write_then_failure_retains_uncertain_evidence(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch, write_sizes=[17])

    def fail_second():
        if e.writes:
            raise ConnectionResetError("synthetic socket reset")

    e.in_write = fail_second
    with pytest.raises(TransmissionUncertain):
        get(e)
    row = json.loads(e.budget.path.read_text().splitlines()[-1])
    assert (row["kind"], row["confirmed_bytes"], row["write_calls"]) == ("TRANSMISSION_UNCERTAIN", 17, 2)
    assert len(e.writes) == 1 and e.budget.used == 1


def test_unexpected_exception_after_entering_write_is_not_retried(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)

    def unexpected():
        raise ValueError("synthetic write implementation failure")

    e.in_write = unexpected
    with pytest.raises(TransmissionUncertain, match="no replay"):
        get(e)
    assert e.budget.used == 1
    assert e.budget.summary()["uncertain_or_unresolved_writes"] == 1


def test_nonblocking_retry_after_deadline_does_not_write_again(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    calls = []

    def want_write():
        calls.append(e.clock())
        raise ssl.SSLWantWriteError()

    def ready_after_cutoff(*args):
        e.clock.tick = 1800.0
        return [], [], []

    e.in_write = want_write
    monkeypatch.setattr("ragnatela.r6_5_deadline.select.select", ready_after_cutoff)
    with pytest.raises(TransmissionUncertain):
        get(e)
    assert len(calls) == 1 and not e.writes and e.budget.used == 1


def test_retry_after_frozen_backoff_stops_before_new_connection(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch, status=503)
    e.clock.tick = 1799.5
    sleeps = []

    def sleep(delay):
        sleeps.append(delay)
        e.clock.sleep(delay)

    class Provider:
        provider_id = "SYNTHETIC"
        minimum_interval_seconds = 0
        transport = e.transport
        begin_collection_attempt = staticmethod(e.transport.begin_collection_attempt)
        drain_request_ledger = staticmethod(e.transport.drain_request_ledger)

        def collect(self, **kwargs):
            get(e)

    config = ObservatoryConfig(state_root=tmp_path / "offline", reconnect_attempts=3)
    provider = Provider()
    service = CollectorService(config, (provider,), clock=e.clock.utc, sleeper=sleep)
    with ObservatoryStore(tmp_path / "retry.db") as store:
        result = service.collect_provider(store, provider, as_of=e.clock.utc())
        assert result["non_retryable_failure"] == "DeadlineReached"
        assert len(store.provider_requests()) == 1
    assert sleeps == [1.0] and e.connection_count == len(e.writes) == 1


def test_recreation_and_idle_connection_obey_deadline(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch, close_after=True)
    get(e)
    e.clock.tick, e.setup_delay = 1799.75, 0.5
    with pytest.raises(DeadlineReached):
        get(e)
    assert e.connection_count == 2 and len(e.writes) == 1
    with pytest.raises(DeadlineReached):
        get(e)
    assert e.connection_count == 2  # no connect or recreation at an expired deadline


def test_idle_ready_connection_at_deadline_never_reused(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    get(e)
    e.clock.tick = 1800
    with pytest.raises(DeadlineReached):
        get(e)
    e.transport.close()
    assert e.connection_count == len(e.writes) == 1


def test_concurrent_close_with_connection_wait_at_deadline(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    connected = threading.Event()
    finish = threading.Event()
    failures = []
    orig = DeadlineHTTPSConnection.connect

    def wait_at_connection(connection):
        orig(connection)
        connected.set()
        assert finish.wait(5)

    def collecting():
        try:
            get(e)
        except DeadlineReached as exc:
            failures.append(type(exc))

    monkeypatch.setattr(DeadlineHTTPSConnection, "connect", wait_at_connection)
    worker = threading.Thread(target=collecting)
    closer = threading.Thread(target=e.transport.close)
    worker.start()
    try:
        assert connected.wait(5)
        e.clock.tick = 1800
        closer.start()
    finally:
        finish.set()
        worker.join(5)
    closer.join(5)
    assert not worker.is_alive() and not closer.is_alive()
    assert failures == [DeadlineReached] and not e.writes


def test_480th_get_charged_481st_fails_and_no_hidden_get(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    for _ in range(480):
        assert get(e)[1] == 200
    with pytest.raises(DeadlineBudgetExhausted):
        get(e)
    assert e.budget.used == len(e.writes) == 480
    assert all(payload.count(b"GET ") == 1 for _, payload in e.writes)
    assert e.connection_count == (480 if policy is HttpsConnectionPolicy.PER_REQUEST else 1)


def test_unbound_direct_send_and_wrong_query_rejected(tmp_path, policy, monkeypatch):
    e = make_fake(tmp_path, policy, monkeypatch)
    connection = e.transport.connection("fixture.invalid", 10.0)
    with pytest.raises(ReadOnlyTransportError):
        connection.request("GET", GET_PATH)
    with pytest.raises(ReadOnlyTransportError):
        connection.send(b"GET / HTTP/1.1\r\n\r\n")
    with pytest.raises(ReadOnlyTransportError):
        e.transport.get(GET_PATH, {}, endpoint_class="SYNTHETIC")
    assert not e.writes and e.budget.used == 0


def test_recovery_preserves_uncertain_reservations_and_original_monotonic_window(tmp_path):
    clock = Clock()
    clock.tick = 1000
    start, deadline = shared._v6_clock_window(T0, T0 + timedelta(seconds=1800), clock, "one", None)
    journal = tmp_path / "journal"
    budget = HardDeadlineBudget(journal, deadline, binding="fixture")
    budget.reserve(POLICIES[0], GET_PATH, 0)  # a crash can occur before any terminal record
    prior = {"monotonic_start": start, "monotonic_deadline": deadline.cutoff, "windows_boot_marker": "one"}
    clock.tick = 2799.75
    clock.utc_adjust = -3600
    _, resumed = shared._v6_clock_window(T0, T0 + timedelta(seconds=1800), clock, "one", prior)
    assert resumed.cutoff == 2800 and resumed.remaining() == 0.25
    recovered = HardDeadlineBudget(journal, resumed, binding="fixture", restore=True)
    assert recovered.used == 1 and recovered.summary()["uncertain_or_unresolved_writes"] == 1
    with pytest.raises(AuthorizationError, match="same-boot"):
        shared._v6_clock_window(T0, T0 + timedelta(seconds=1800), clock, "two", prior)
    clock.tick = 2800
    with pytest.raises(AuthorizationError, match="unexpired"):
        shared._v6_clock_window(T0, T0 + timedelta(seconds=1800), clock, "one", prior)
    with pytest.raises(DeadlineReached):
        recovered.reserve(POLICIES[0], GET_PATH, 0)


@pytest.mark.parametrize("damage", ["missing", "torn", "binding"])
def test_unreadable_or_inconsistent_recovery_never_resets_budget(tmp_path, damage):
    deadline = TransmissionDeadline(1800, Clock())
    path = tmp_path / "journal"
    value = HardDeadlineBudget(path, deadline, binding="fixture")
    value.reserve(POLICIES[0], GET_PATH, 0)
    if damage == "missing":
        path.unlink()
    elif damage == "torn":
        with path.open("ab") as stream:
            stream.write(b"{")
    with pytest.raises(DeadlineJournalError):
        HardDeadlineBudget(
            path, deadline, binding="other" if damage == "binding" else "fixture", restore=True
        )


def test_protocol_v6_binds_deadline_revision_and_rejects_old_and_pending_receipts(tmp_path):
    old, new = (p("1" * 40, "2" * 40) for p in (R654Protocol, R655Protocol))
    v5, v6 = old.payload(), new.payload()
    assert {k for k in v5 if v5[k] != v6[k]} == {"protocol"}
    assert set(v6) - set(v5) == {"deadline_transmission_policy"}
    options = {"run_id": "OFFLINE", "state_root": tmp_path / "state", "evidence_root": tmp_path / "evidence"}
    draft = authorization_draft(protocol=new, **options)
    assert draft["approved_timestamp"] is None and draft["decision"] == "PENDING_OWNER_DECISION"
    with pytest.raises(AuthorizationError):
        validate_authorization(draft, protocol=new, now=T0, **options)
    prior = authorization_draft(protocol=old, **options)
    prior.update(decision="AUTHORIZED", approved_timestamp=T0.isoformat())
    with pytest.raises(AuthorizationError, match="schema"):
        validate_authorization(prior, protocol=new, now=T0, **options)


def test_runner_persists_stopped_and_releases_fence_after_write_uncertainty(tmp_path, monkeypatch):
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    new = R655Protocol("1" * 40, "2" * 40)
    draft = authorization_draft(protocol=new, run_id="OFFLINE", state_root=state, evidence_root=evidence)
    draft.update(decision="AUTHORIZED", approved_timestamp=T0.isoformat())
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(draft), encoding="utf-8")
    clock, sends = Clock(), []
    original = shared._v6_provider

    def synthetic_provider(material, policy, budget, now):
        provider = original(material, policy, budget, now)
        wrapper = provider.transport
        make = wrapper.connection

        def isolated_connection(host, timeout):
            connection = make(host, timeout)

            def connect():
                def advance_at_send():
                    clock.tick = 1800.25

                fake = SimpleNamespace(
                    clock=clock, writes=sends, in_write=advance_at_send, before_write=None, write_sizes=[]
                )
                connection.sock = SocketFixture(fake)

            connection.connect = connect
            return connection

        wrapper.transport.connection_factory = isolated_connection
        return provider

    monkeypatch.setattr(shared, "_v6_provider", synthetic_provider)
    monkeypatch.setattr(shared, "_windows_boot_marker", lambda: "fixture")
    monkeypatch.setattr(shared, "audit_conflicts_v5", lambda *a, **k: ((), {"attempts": ("SYNTHETIC",)}))
    result = shared.run_live_ab(
        receipt_path=path,
        run_id="OFFLINE",
        state_root=state,
        evidence_root=evidence,
        repository_root=tmp_path,
        candidate_commit="1" * 40,
        candidate_tree="2" * 40,
        utc_clock=lambda: T0,
        monotonic=clock,
        sleeper=clock.sleep,
        protocol_type=R655Protocol,
        candidate_verifier=lambda *_: None,
        clock_probe=lambda: shared.ClockEvidence(True, 0, "synthetic"),
        credential_loader=lambda: SecretMaterial(
            CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "synthetic-only"
        ),
    )
    assert len(sends) == 1 and result["transmitted_gets"] == 0
    assert result["conservatively_charged_gets"] == 1 and result["stop_reason"] == "TransmissionUncertain"
    assert result["final_verification"]["service_state"] == "STOPPED"
    assert result["final_verification"]["ownership_state"] == "RELEASED"
    assert len(result["completed_arms"]) == 1 and result["completed_arms"][0]["status"] == "FAILED"
    cp = json.loads((evidence / "checkpoint.json").read_bytes())
    assert cp["state"] == "STOPPED" and cp["monotonic_deadline"] == 1800
    with ObservatoryStore.open_read_only(state / "ragnatela.sqlite3") as store:
        provider_rows = store.provider_requests()
        assert len(provider_rows) == 1 and provider_rows[0]["outcome"] == "FAILED"
    manifest = json.loads((evidence / "evidence-manifest.json").read_bytes())
    assert len(manifest["files"]) == 6


@pytest.fixture(scope="module")
def local_certificate(tmp_path_factory):
    openssl = shutil.which("openssl")
    if not openssl:
        bundled = Path("C:/Program Files/Git/usr/bin/openssl.exe")
        if bundled.is_file():
            openssl = str(bundled)
    if not openssl:
        pytest.skip("test-only OpenSSL executable unavailable for loopback certificate")
    folder = tmp_path_factory.mktemp("r655-loopback-certificate")
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run(  # nosec B603 - local test-only certificate fixture
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-nodes",
            "-days",
            "2",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        timeout=15,
    )
    return key, cert


@pytest.mark.parametrize("cross_in_tls", [False, True])
def test_verified_loopback_https_after_tls_guard(tmp_path, policy, local_certificate, cross_in_tls):
    key, cert = local_certificate
    clock = Clock()
    clock.tick = 1799.75
    observed = []
    handshakes = []

    class Loopback(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            observed.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(cert, key)

    def advance_during_handshake(_socket, name, _context):
        handshakes.append(name)
        if cross_in_tls:
            clock.tick = 1800.25

    server_ctx.set_servername_callback(advance_during_handshake)
    client_ctx = ssl.create_default_context(cafile=str(cert))
    with ThreadingHTTPServer(("127.0.0.1", 0), Loopback) as server:
        server.socket = server_ctx.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        constructor = (
            PersistentReadOnlyHttpsTransport
            if policy is HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
            else ReadOnlyHttpsTransport
        )
        delegate = constructor("SYNTHETIC", f"localhost:{server.server_port}", frozenset(R65_ALLOWED_PATHS))
        deadline = TransmissionDeadline(1800, clock)
        budget = HardDeadlineBudget(tmp_path / "loopback-journal", deadline, binding="loopback-fixture")
        wrapper = HardDeadlineTransport(delegate, policy=policy, budget=budget)
        delegate.connection_factory = lambda host, timeout: DeadlineHTTPSConnection(
            host,
            timeout,
            scope=wrapper._scope,
            deadline=deadline,
            context=client_ctx,
        )
        try:
            if cross_in_tls:
                with pytest.raises(DeadlineReached):
                    wrapper.get(GET_PATH, R65_QUERY, endpoint_class="SYNTHETIC")
                assert budget.used == 0
            else:
                assert wrapper.get(GET_PATH, R65_QUERY, endpoint_class="SYNTHETIC") == (b"{}", 200)
                assert wrapper.get(GET_PATH, R65_QUERY, endpoint_class="SYNTHETIC") == (b"{}", 200)
                assert budget.summary()["confirmed_http_writes"] == 2
        finally:
            wrapper.close()
            server.shutdown()
            thread.join(timeout=2)
    expected_handshakes = 1 if cross_in_tls or policy is HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL else 2
    assert handshakes == ["localhost"] * expected_handshakes
    assert len(observed) == (0 if cross_in_tls else 2)
