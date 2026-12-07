from __future__ import annotations

import http.client
import json
import shutil
import ssl
import statistics
import subprocess
import threading
import time
import tracemalloc
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from ragnatela.live_providers import (
    HttpsConnectionPolicy,
    OandaPracticeCandlesProvider,
    PersistentConnectionState,
    PersistentReadOnlyHttpsTransport,
    ReadOnlyHttpsTransport,
    ReadOnlyTransportError,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_service import CollectorService

READ_ONLY_PATH = "/v3/instruments/XAU_USD/candles"
SILVER_PATH = "/v3/instruments/XAG_USD/candles"


@dataclass
class Reply:
    status: int = 200
    body: bytes = b"{}"
    headers: dict[str, str] = field(default_factory=dict)
    delay: float = 0.0
    body_delay: float = 0.0
    truncate_to: int | None = None
    close_without_header: bool = False


class ScriptedHttpsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, replies: list[Reply]) -> None:
        self.replies = deque(replies)
        self.accepted_connections = 0
        self.requests = 0
        self.active_requests = 0
        self.maximum_active_requests = 0
        self.metrics_lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), ScriptedHandler)

    def get_request(self) -> tuple[Any, Any]:
        request = super().get_request()
        with self.metrics_lock:
            self.accepted_connections += 1
        return request


class ScriptedHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        server: ScriptedHttpsServer = self.server  # type: ignore[assignment]
        with server.metrics_lock:
            server.requests += 1
            server.active_requests += 1
            server.maximum_active_requests = max(server.maximum_active_requests, server.active_requests)
            reply = server.replies.popleft() if server.replies else Reply()
        try:
            if reply.delay:
                time.sleep(reply.delay)
            self.send_response(reply.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply.body)))
            self.send_header("RequestID", f"local-{server.requests}")
            for name, value in reply.headers.items():
                self.send_header(name, value)
            self.end_headers()
            if reply.body_delay:
                time.sleep(reply.body_delay)
            body = reply.body if reply.truncate_to is None else reply.body[: reply.truncate_to]
            try:
                self.wfile.write(body)
                self.wfile.flush()
            except OSError:
                self.close_connection = True
            if reply.truncate_to is not None or reply.close_without_header:
                self.close_connection = True
        finally:
            with server.metrics_lock:
                server.active_requests -= 1

    def log_message(self, _format: str, *_args: object) -> None:
        return


def _openssl() -> str:
    candidates = (
        shutil.which("openssl"),
        r"C:\Program Files\Git\usr\bin\openssl.exe",
        r"C:\Program Files\Git\mingw64\bin\openssl.exe",
    )
    executable = next((value for value in candidates if value and Path(value).is_file()), None)
    if executable is None:
        raise RuntimeError("OpenSSL is required to generate the isolated localhost test certificate")
    return executable


def _certificate(root: Path) -> tuple[Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    certificate = root / "localhost-cert.pem"
    private_key = root / "localhost-key.pem"
    subprocess.run(
        [
            _openssl(),
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(private_key),
            "-out",
            str(certificate),
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1,DNS:localhost",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return certificate, private_key


@contextmanager
def https_fixture(tmp_path: Path, replies: list[Reply]) -> Iterator[tuple[ScriptedHttpsServer, Any]]:
    certificate, private_key = _certificate(tmp_path)
    server = ScriptedHttpsServer(replies)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(certificate, private_key)
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, name="r6-4-local-https", daemon=True)
    thread.start()
    client_context = ssl.create_default_context(cafile=str(certificate))
    assert client_context.check_hostname is True
    assert client_context.verify_mode == ssl.CERT_REQUIRED

    def factory(host: str, timeout: float) -> http.client.HTTPSConnection:
        assert host == "127.0.0.1"
        return http.client.HTTPSConnection(host, server.server_port, timeout=timeout, context=client_context)

    try:
        yield server, factory
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


def _transport(factory: Any, *, persistent: bool = True, timeout: float = 2.0) -> ReadOnlyHttpsTransport:
    transport_type = PersistentReadOnlyHttpsTransport if persistent else ReadOnlyHttpsTransport
    return transport_type(
        provider="OANDA_PRACTICE_CANDLES",
        allowed_host="127.0.0.1",
        allowed_paths=frozenset({READ_ONLY_PATH, SILVER_PATH}),
        timeout_seconds=timeout,
        authorization="Bearer fixture-only-secret",
        connection_factory=factory,
    )


def _latency_summary(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    percentile_index = max(0, min(len(ordered) - 1, round(0.95 * (len(ordered) - 1))))
    return {
        "minimum_ms": round(ordered[0], 6),
        "median_ms": round(statistics.median(ordered), 6),
        "p95_ms": round(ordered[percentile_index], 6),
        "maximum_ms": round(ordered[-1], 6),
    }


def run_offline_ab(root: Path, request_count: int = 10) -> dict[str, Any]:
    """Run the reproducible localhost-only transport comparison used by R6.4 evidence."""
    bodies = [json.dumps({"sequence": index}, sort_keys=True).encode() for index in range(request_count)]
    result: dict[str, Any] = {
        "identity": "RAGNATELA_R6_4_OFFLINE_AB_V1",
        "request_count_per_transport": request_count,
        "external_provider_requests": 0,
    }
    observed: dict[str, list[bytes]] = {}
    for name, persistent in (("per_request", False), ("persistent_experimental", True)):
        with (
            https_fixture(root / name, [Reply(body=body) for body in bodies]) as (
                server,
                factory,
            ),
            _transport(factory, persistent=persistent) as transport,
        ):
            tracemalloc.start()
            latencies: list[float] = []
            payloads: list[bytes] = []
            for _ in bodies:
                started = time.perf_counter()
                payloads.append(transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[0])
                latencies.append((time.perf_counter() - started) * 1000)
            _, peak_memory = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            ledger = transport.drain_request_ledger()
            result[name] = {
                "get_attempts": server.requests,
                "accepted_tcp_tls_connections": server.accepted_connections,
                "tls_handshakes_inferred_from_accepted_connections": server.accepted_connections,
                "successful_requests": sum(row["outcome"] == "SUCCESS" for row in ledger),
                "failed_requests": sum(row["outcome"] != "SUCCESS" for row in ledger),
                "response_bytes": sum(len(payload) for payload in payloads),
                "connection_recreations": sum(
                    bool(row["details"].get("connection_recreated")) for row in ledger
                ),
                "latency": _latency_summary(latencies),
                "tracemalloc_peak_bytes": peak_memory,
                "retained_connection_after_close": False,
            }
            observed[name] = payloads
    result["semantic_equivalence"] = observed["per_request"] == observed["persistent_experimental"] == bodies
    return result


@pytest.mark.parametrize("request_count", [2, 10])
def test_real_https_requests_reuse_exactly_one_tls_connection(tmp_path: Path, request_count: int) -> None:
    with (
        https_fixture(tmp_path, [Reply() for _ in range(request_count)]) as (
            server,
            factory,
        ),
        _transport(factory) as transport,
    ):
        for _ in range(request_count):
            assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES") == (b"{}", 200)
        rows = transport.drain_request_ledger()
        assert server.accepted_connections == 1
        assert transport.connection_generation == 1
        assert [row["details"]["connection_reused"] for row in rows] == [False] + [True] * (request_count - 1)


def test_offline_ab_has_identical_responses_and_ten_connections_versus_one(
    tmp_path: Path,
) -> None:
    result = run_offline_ab(tmp_path)
    assert result["semantic_equivalence"] is True
    assert result["per_request"]["accepted_tcp_tls_connections"] == 10
    assert result["persistent_experimental"]["accepted_tcp_tls_connections"] == 1
    assert result["per_request"]["get_attempts"] == 10
    assert result["persistent_experimental"]["get_attempts"] == 10
    assert result["external_provider_requests"] == 0


def test_oanda_gold_and_silver_share_connection_without_changing_candle_semantics(
    tmp_path: Path,
) -> None:
    def payload(symbol: str, close: str) -> bytes:
        component = {"o": close, "h": close, "l": close, "c": close}
        return json.dumps(
            {
                "instrument": symbol,
                "candles": [
                    {
                        "complete": True,
                        "time": "2026-12-07T11:00:00Z",
                        "volume": 1,
                        "mid": component,
                        "bid": component,
                        "ask": component,
                    }
                ],
            }
        ).encode()

    replies = [Reply(body=payload("XAU_USD", "2000")), Reply(body=payload("XAG_USD", "25"))]
    with https_fixture(tmp_path, replies) as (server, factory):
        transport = _transport(factory)
        provider = OandaPracticeCandlesProvider("fixture", transport=transport)
        batch = provider.collect(
            cursor=None,
            as_of=datetime.fromisoformat("2026-12-07T11:05:00+00:00"),
            run_id="offline-chain",
        )
        assert [row.instrument for row in batch.observations] == ["XAUUSD", "XAGUSD"]
        assert all("COMPLETED_CANDLE" in row.quality_flags for row in batch.observations)
        assert server.accepted_connections == 1
        rows = transport.drain_request_ledger()
        assert {row["details"]["instrument"] for row in rows} == {"XAU_USD", "XAG_USD"}
        assert {row["details"]["request_chain_id"] for row in rows} == {"offline-chain"}
        transport.close()


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_framed_http_failure_is_visible_and_safe_connection_can_be_reused(
    tmp_path: Path, status: int
) -> None:
    with (
        https_fixture(tmp_path, [Reply(status=status, body=b"failure"), Reply()]) as (
            server,
            factory,
        ),
        _transport(factory) as transport,
    ):
        with pytest.raises(ReadOnlyTransportError, match=f"HTTP {status}"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
        rows = transport.drain_request_ledger()
        assert rows[0]["status_code"] == status
        assert rows[0]["outcome"] == "FAILED"
        assert rows[1]["details"]["connection_reused"] is True
        assert server.accepted_connections == 1


def test_server_directed_close_recreates_only_on_next_request(tmp_path: Path) -> None:
    replies = [Reply(headers={"Connection": "close"}), Reply()]
    with https_fixture(tmp_path, replies) as (server, factory), _transport(factory) as transport:
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
        first = transport.drain_request_ledger()[0]
        assert first["details"]["server_directed_close"] is True
        assert transport.state is PersistentConnectionState.RECREATE_REQUIRED
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
        second = transport.drain_request_ledger()[0]
        assert second["details"]["connection_recreated"] is True
        assert second["details"]["recreation_reason"] == "SERVER_DIRECTED_CLOSE"
        assert transport.connection_generation == 2
        assert server.accepted_connections == 2


def test_partial_response_invalidates_and_cannot_contaminate_recovery(tmp_path: Path) -> None:
    replies = [Reply(body=b"0123456789", truncate_to=4), Reply(body=b"clean")]
    with https_fixture(tmp_path, replies) as (server, factory), _transport(factory) as transport:
        with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
        failed = transport.drain_request_ledger()[0]
        assert failed["details"]["error_type"] == "IncompleteRead"
        assert transport.state is PersistentConnectionState.RECREATE_REQUIRED
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES") == (b"clean", 200)
        assert transport.connection_generation == 2
        assert server.accepted_connections == 2


def test_idle_close_fails_one_attempt_then_next_attempt_recreates(tmp_path: Path) -> None:
    replies = [Reply(close_without_header=True), Reply(body=b"recovered")]
    with https_fixture(tmp_path, replies) as (server, factory), _transport(factory) as transport:
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
        with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES") == (
            b"recovered",
            200,
        )
        assert transport.connection_generation == 2
        assert server.accepted_connections == 2


def test_tls_verification_failure_is_visible_and_connection_never_becomes_ready(
    tmp_path: Path,
) -> None:
    with https_fixture(tmp_path, [Reply()]) as (server, _trusted_factory):
        untrusted = ssl.create_default_context()

        def factory(host: str, timeout: float) -> http.client.HTTPSConnection:
            return http.client.HTTPSConnection(host, server.server_port, timeout=timeout, context=untrusted)

        transport = _transport(factory)
        with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
        row = transport.drain_request_ledger()[0]
        assert row["details"]["error_type"] == "SSLCertVerificationError"
        assert transport.connection_generation == 0
        assert transport.state is PersistentConnectionState.RECREATE_REQUIRED
        transport.close()


@pytest.mark.parametrize("delay_field", ["delay", "body_delay"])
def test_slow_headers_and_slow_body_timeout_invalidate_connection(tmp_path: Path, delay_field: str) -> None:
    reply = Reply(body=b"slow", **{delay_field: 0.2})
    with (
        https_fixture(tmp_path, [reply]) as (_server, factory),
        _transport(factory, timeout=0.05) as transport,
    ):
        with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
        row = transport.drain_request_ledger()[0]
        assert row["details"]["failure_class"] == "CLIENT_TIMEOUT"
        assert transport.state is PersistentConnectionState.RECREATE_REQUIRED


def test_simultaneous_real_requests_are_serialized_on_one_connection(tmp_path: Path) -> None:
    with (
        https_fixture(tmp_path, [Reply(delay=0.1), Reply(delay=0.1)]) as (
            server,
            factory,
        ),
        _transport(factory) as transport,
    ):
        barrier = threading.Barrier(3)
        results: list[int] = []

        def request() -> None:
            barrier.wait()
            results.append(transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1])

        threads = [threading.Thread(target=request) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=3)
            assert not thread.is_alive()
        assert results == [200, 200]
        assert server.maximum_active_requests == 1
        assert server.accepted_connections == 1


def test_close_during_request_waits_then_prevents_queued_or_future_requests(tmp_path: Path) -> None:
    with https_fixture(tmp_path, [Reply(delay=0.2)]) as (_server, factory):
        transport = _transport(factory)
        request_done = threading.Event()

        def request() -> None:
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
            request_done.set()

        worker = threading.Thread(target=request)
        worker.start()
        time.sleep(0.05)
        transport.close()
        worker.join(timeout=3)
        assert request_done.is_set()
        assert transport.state is PersistentConnectionState.CLOSED
        transport.close()
        with pytest.raises(ReadOnlyTransportError, match="closed"):
            transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")


class FakeResponse:
    status = 200
    will_close = False

    @staticmethod
    def getheader(_name: str) -> None:
        return None

    @staticmethod
    def read(_limit: int) -> bytes:
        return b"{}"


class FakeConnection:
    def __init__(
        self,
        *,
        request_error: BaseException | None = None,
        connect_error: BaseException | None = None,
    ) -> None:
        self.request_error = request_error
        self.connect_error = connect_error
        self.closed = False
        self.requests = 0

    def connect(self) -> None:
        if self.connect_error is not None:
            raise self.connect_error

    def request(self, method: str, _target: str, *, headers: dict[str, str]) -> None:
        assert method == "GET"
        assert headers["Authorization"] == "Bearer fixture-only-secret"
        self.requests += 1
        if self.request_error is not None:
            raise self.request_error

    @staticmethod
    def getresponse() -> FakeResponse:
        return FakeResponse()

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize(
    ("failure", "failure_class"),
    [
        (ConnectionResetError("reset"), "CLIENT_TRANSPORT"),
        (BrokenPipeError("broken"), "CLIENT_TRANSPORT"),
        (TimeoutError("timeout"), "CLIENT_TIMEOUT"),
        (http.client.BadStatusLine("bad"), "CLIENT_TRANSPORT"),
        (http.client.RemoteDisconnected("eof"), "CLIENT_TRANSPORT"),
    ],
)
def test_transport_failures_invalidate_without_hidden_retry(
    failure: BaseException, failure_class: str
) -> None:
    connections: list[FakeConnection] = []

    def factory(_host: str, _timeout: float) -> FakeConnection:
        connection = FakeConnection(request_error=failure if not connections else None)
        connections.append(connection)
        return connection

    transport = _transport(factory)
    with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
        transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
    assert len(connections) == 1
    failed = transport.drain_request_ledger()[0]
    assert failed["details"]["failure_class"] == failure_class
    assert connections[0].requests == 1
    assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
    assert len(connections) == 2
    assert transport.connection_generation == 2
    transport.close()


@pytest.mark.parametrize(
    "failure",
    [OSError("synthetic DNS failure"), ConnectionRefusedError("synthetic refusal")],
)
def test_connection_establishment_failure_has_no_hidden_get(failure: OSError) -> None:
    connections: list[FakeConnection] = []

    def factory(_host: str, _timeout: float) -> FakeConnection:
        connection = FakeConnection(connect_error=failure)
        connections.append(connection)
        return connection

    transport = _transport(factory)
    with pytest.raises(ReadOnlyTransportError, match="provider request failed"):
        transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
    assert len(connections) == 1
    assert connections[0].requests == 0
    assert transport.connection_generation == 0
    assert transport.state is PersistentConnectionState.RECREATE_REQUIRED
    transport.close()


def test_failure_releases_lock_and_separate_instances_never_share_connections() -> None:
    created: list[FakeConnection] = []

    def factory(_host: str, _timeout: float) -> FakeConnection:
        connection = FakeConnection(
            request_error=ConnectionResetError("one injected reset") if not created else None
        )
        created.append(connection)
        return connection

    first = _transport(factory)
    second = _transport(factory)
    with pytest.raises(ReadOnlyTransportError):
        first.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
    assert first.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
    assert second.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
    assert first.connection_generation == 2
    assert second.connection_generation == 1
    assert first._connection is not second._connection
    first.close()
    second.close()


def test_byte_budget_invalidates_unread_body() -> None:
    class LargeResponse(FakeResponse):
        @staticmethod
        def read(_limit: int) -> bytes:
            return b"12345"

    class LargeConnection(FakeConnection):
        @staticmethod
        def getresponse() -> LargeResponse:
            return LargeResponse()

    transport = PersistentReadOnlyHttpsTransport(
        provider="TEST",
        allowed_host="example.invalid",
        allowed_paths=frozenset({READ_ONLY_PATH}),
        maximum_bytes=4,
        authorization="Bearer fixture-only-secret",
        connection_factory=lambda _host, _timeout: LargeConnection(),
    )
    with pytest.raises(ReadOnlyTransportError, match="byte budget"):
        transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")
    row = transport.drain_request_ledger()[0]
    assert row["details"]["connection_invalidated_reason"] == "UNCONSUMED_RESPONSE_BODY"
    assert transport.state is PersistentConnectionState.RECREATE_REQUIRED
    transport.close()


def test_default_policy_is_per_request_and_invalid_policy_fails_closed() -> None:
    default = OandaPracticeCandlesProvider("fixture")
    assert type(default.transport) is ReadOnlyHttpsTransport
    default.transport.close()
    experimental = OandaPracticeCandlesProvider(
        "fixture", connection_policy=HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
    )
    assert isinstance(experimental.transport, PersistentReadOnlyHttpsTransport)
    experimental.transport.close()
    with pytest.raises(ValueError, match="unsupported HTTPS connection policy"):
        OandaPracticeCandlesProvider("fixture", connection_policy="PERSISTENT")


def test_security_allowlist_repr_and_diagnostics_exclude_credentials() -> None:
    connection = FakeConnection()
    transport = _transport(lambda _host, _timeout: connection)
    assert "fixture-only-secret" not in repr(transport)
    with pytest.raises(ReadOnlyTransportError, match="allow-list"):
        transport.get("/v3/accounts/account/orders", {}, endpoint_class="FORBIDDEN")
    transport.begin_request_chain("chain-1")
    assert transport.get(READ_ONLY_PATH, {"granularity": "M5"}, endpoint_class="CANDLES")[1] == 200
    serialized = json.dumps(transport.drain_request_ledger())
    assert "fixture-only-secret" not in serialized
    assert "/accounts/" not in serialized
    assert "chain-1" in serialized
    transport.close()


def test_context_manager_and_repeated_close_are_deterministic() -> None:
    connection = FakeConnection()
    with _transport(lambda _host, _timeout: connection) as transport:
        assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200
    assert connection.closed is True
    assert transport.state is PersistentConnectionState.CLOSED
    transport.close()


def test_collector_close_releases_provider_transport(tmp_path: Path) -> None:
    connection = FakeConnection()
    transport = _transport(lambda _host, _timeout: connection)
    assert transport.get(READ_ONLY_PATH, {}, endpoint_class="CANDLES")[1] == 200

    class Provider:
        provider_id = "FIXTURE"
        minimum_interval_seconds = 0.0

        def __init__(self) -> None:
            self.transport = transport

    service = CollectorService(ObservatoryConfig(state_root=tmp_path), (Provider(),))
    service.close()
    assert connection.closed is True
    assert transport.state is PersistentConnectionState.CLOSED
