"""Bounded, read-only live providers for the R3 observatory.

Only explicitly allow-listed HTTPS GET endpoints are reachable from this
module.  It contains no account-state, order, trade, or position routes.
"""

from __future__ import annotations

import csv
import http.client
import json
import ssl
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from hashlib import sha256
from io import StringIO
from typing import Any, ClassVar, Self
from uuid import uuid4

from ragnatela.observatory_contracts import (
    DataQuality,
    MarketStatus,
    NonRetryableCollectionError,
    ObservationRecord,
    iso,
    utc,
)
from ragnatela.observatory_providers import ProviderBatch

OANDA_PRACTICE_HOST = "api-fxpractice.oanda.com"
FEDERAL_RESERVE_HOST = "www.federalreserve.gov"
H10_PACKAGE = "122e3bcb627e8e53f1bf72a1a09cfb81"
H15_PACKAGE = "bf17364827e38702b42a58cf8eaa3f78"


class ReadOnlyTransportError(RuntimeError):
    pass


class HttpsConnectionPolicy(str, Enum):
    """Explicit transport selection; the frozen per-request policy remains the default."""

    PER_REQUEST = "PER_REQUEST"
    PERSISTENT_EXPERIMENTAL = "PERSISTENT_EXPERIMENTAL"


class PersistentConnectionState(str, Enum):
    NEW = "NEW"
    CONNECTING = "CONNECTING"
    READY = "READY"
    IN_REQUEST = "IN_REQUEST"
    RECREATE_REQUIRED = "RECREATE_REQUIRED"
    CLOSED = "CLOSED"


def _safe_response_header(value: str | None) -> str | None:
    """Return a bounded printable response-header value, never request credentials."""
    if value is None:
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > 200:
        return None
    if any(ord(character) < 32 or ord(character) > 126 for character in candidate):
        return None
    return candidate


def _urlencode(values: Mapping[str, str]) -> str:
    """Encode the restricted ASCII query vocabulary without a URL framework."""
    safe = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"

    def quote(value: str) -> str:
        return "".join(chr(byte) if byte in safe else f"%{byte:02X}" for byte in value.encode("utf-8"))

    return "&".join(f"{quote(key)}={quote(value)}" for key, value in sorted(values.items()))


@dataclass(slots=True)
class ReadOnlyHttpsTransport:
    """Minimal HTTPS GET transport with a redacted request ledger."""

    provider: str
    allowed_host: str
    allowed_paths: frozenset[str]
    timeout_seconds: float = 10.0
    maximum_bytes: int = 2_000_000
    authorization: str | None = field(default=None, repr=False)
    user_agent: str = "RAGNATELA-R3/1.0 (read-only research)"
    connection_factory: Callable[[str, float], http.client.HTTPSConnection] | None = field(
        default=None, repr=False
    )
    _ledger: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _ledger_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _request_chain_id: str | None = field(default=None, init=False, repr=False)
    _per_request_generation: int = field(default=0, init=False, repr=False)
    _generation_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def _new_connection(self) -> http.client.HTTPSConnection:
        if self.connection_factory is not None:
            return self.connection_factory(self.allowed_host, self.timeout_seconds)
        return http.client.HTTPSConnection(
            self.allowed_host,
            timeout=self.timeout_seconds,
            context=ssl.create_default_context(),
        )

    def begin_request_chain(self, request_chain_id: str) -> None:
        safe = _safe_response_header(request_chain_id)
        if safe is None:
            raise ValueError("request-chain identifier is not safe")
        self._request_chain_id = safe

    def _append_ledger(self, record: dict[str, Any]) -> None:
        with self._ledger_lock:
            self._ledger.append(record)

    def get(
        self, path: str, query: Mapping[str, str], *, endpoint_class: str, retry_count: int = 0
    ) -> tuple[bytes, int]:
        if path not in self.allowed_paths:
            raise ReadOnlyTransportError("endpoint is not in the read-only allow-list")
        if self.timeout_seconds <= 0 or self.maximum_bytes <= 0:
            raise ValueError("transport limits must be positive")
        target = f"{path}?{_urlencode(query)}"
        headers = {"Accept": "application/json,text/csv", "User-Agent": self.user_agent}
        if self.authorization:
            headers["Authorization"] = self.authorization
        started = datetime.now(UTC)
        started_monotonic = time.perf_counter()
        status: int | None = None
        payload = b""
        outcome = "FAILED"
        rate_limit = "NOT_OBSERVED"
        details: dict[str, Any] = {
            "sanitized_path": path,
            "connection_policy": HttpsConnectionPolicy.PER_REQUEST.value,
            "connection_reused": False,
            "connection_generation": None,
            "connection_recreated": False,
            "connection_state": "NEW_PER_REQUEST",
            "transport_timeout_seconds": self.timeout_seconds,
        }
        if self._request_chain_id is not None:
            details["request_chain_id"] = self._request_chain_id
        if "granularity" in query:
            details["granularity"] = query["granularity"]
        instrument = path.split("/instruments/", 1)[1].split("/", 1)[0] if "/instruments/" in path else None
        if instrument is not None:
            details["instrument"] = instrument
        try:
            with self._generation_lock:
                self._per_request_generation += 1
                details["connection_generation"] = self._per_request_generation
            connection = self._new_connection()
            try:
                connection.request("GET", target, headers=headers)
                response = connection.getresponse()
                status = int(response.status)
                get_header = getattr(response, "getheader", None)
                provider_request_id = _safe_response_header(
                    (get_header("RequestID") or get_header("X-Request-ID")) if callable(get_header) else None
                )
                retry_after = _safe_response_header(
                    get_header("Retry-After") if callable(get_header) else None
                )
                if provider_request_id is not None:
                    details["provider_request_id"] = provider_request_id
                if retry_after is not None:
                    details["retry_after"] = retry_after
                rate_limit = "OBSERVED" if status == 429 else "NOT_OBSERVED"
                payload = response.read(self.maximum_bytes + 1)
                if len(payload) > self.maximum_bytes:
                    details["failure_class"] = "RESPONSE_BYTE_BUDGET"
                    raise ReadOnlyTransportError("response exceeded bounded byte budget")
                if status >= 400:
                    details["failure_class"] = (
                        "UPSTREAM_GATEWAY_HTTP_STATUS" if status in {502, 503, 504} else "HTTP_STATUS"
                    )
                    raise ReadOnlyTransportError(f"provider returned HTTP {status}")
                if 300 <= status < 400:
                    details["failure_class"] = "REDIRECT_REJECTED"
                    raise ReadOnlyTransportError("provider redirect rejected")
                outcome = "SUCCESS"
            finally:
                connection.close()
                details["connection_state"] = "CLOSED_AFTER_REQUEST"
        except NonRetryableCollectionError as exc:
            details["failure_class"] = type(exc).__name__
            raise
        except TimeoutError as exc:
            details.update({"error_type": type(exc).__name__, "failure_class": "CLIENT_TIMEOUT"})
            raise ReadOnlyTransportError("provider request failed") from exc
        except (http.client.HTTPException, OSError) as exc:
            details.update({"error_type": type(exc).__name__, "failure_class": "CLIENT_TRANSPORT"})
            raise ReadOnlyTransportError("provider request failed") from exc
        finally:
            finished = datetime.now(UTC)
            details["request_duration_ms"] = round(
                max(0.0, (time.perf_counter() - started_monotonic) * 1000), 6
            )
            identity = {
                "provider": self.provider,
                "endpoint_class": endpoint_class,
                "started_at": iso(started),
                "finished_at": iso(finished),
                "nonce": uuid4().hex,
            }
            self._append_ledger(
                {
                    "request_id": sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest(),
                    "provider": self.provider,
                    "endpoint_class": endpoint_class,
                    "http_method": "GET",
                    "started_at": iso(started),
                    "finished_at": iso(finished),
                    "outcome": outcome,
                    "status_code": status,
                    "record_count": 0,
                    "bytes_received": len(payload),
                    "retry_count": retry_count,
                    "rate_limit_state": rate_limit,
                    "estimated_expenditure_usd": "0",
                    "data_quality": "PENDING_PARSE" if outcome == "SUCCESS" else "UNAVAILABLE",
                    "details": details,
                }
            )
        return payload, status or 0

    def close(self) -> None:
        """Per-request mode retains no connection between calls."""

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def finish_request(self, *, record_count: int, data_quality: str) -> None:
        with self._ledger_lock:
            if not self._ledger:
                raise RuntimeError("no request is awaiting parse status")
            self._ledger[-1]["record_count"] = record_count
            self._ledger[-1]["data_quality"] = data_quality

    def drain_request_ledger(self) -> tuple[dict[str, Any], ...]:
        with self._ledger_lock:
            records = tuple(self._ledger)
            self._ledger.clear()
        return records


@dataclass(slots=True)
class PersistentReadOnlyHttpsTransport(ReadOnlyHttpsTransport):
    """One serialized, host-bound HTTPS connection with fail-closed recreation.

    This layer never repeats a GET. A failed call invalidates ambiguous connection
    state; only a later collector-controlled attempt may establish a replacement.
    """

    _connection: http.client.HTTPSConnection | None = field(default=None, init=False, repr=False)
    _connection_generation: int = field(default=0, init=False, repr=False)
    _state: PersistentConnectionState = field(default=PersistentConnectionState.NEW, init=False, repr=False)
    _pending_recreation_reason: str | None = field(default=None, init=False, repr=False)
    _connection_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _connected_monotonic: float | None = field(default=None, init=False, repr=False)
    _last_completed_monotonic: float | None = field(default=None, init=False, repr=False)
    _requests_on_connection: int = field(default=0, init=False, repr=False)

    @property
    def connection_generation(self) -> int:
        return self._connection_generation

    @property
    def state(self) -> PersistentConnectionState:
        return self._state

    def _invalidate(self, reason: str) -> None:
        connection = self._connection
        self._connection = None
        self._connected_monotonic = None
        self._last_completed_monotonic = None
        self._requests_on_connection = 0
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass
        if self._state is not PersistentConnectionState.CLOSED:
            self._state = PersistentConnectionState.RECREATE_REQUIRED
            self._pending_recreation_reason = reason

    def _establish(self, details: dict[str, Any]) -> tuple[http.client.HTTPSConnection, bool]:
        if self._state is PersistentConnectionState.CLOSED:
            raise ReadOnlyTransportError("transport is closed")
        if self._connection is not None and self._state is PersistentConnectionState.READY:
            return self._connection, True
        recreation_reason = self._pending_recreation_reason
        self._state = PersistentConnectionState.CONNECTING
        connection = self._new_connection()
        connect_started = time.perf_counter()
        try:
            connection.connect()
        except BaseException:
            try:
                connection.close()
            except OSError:
                pass
            self._state = PersistentConnectionState.RECREATE_REQUIRED
            if self._pending_recreation_reason is None:
                self._pending_recreation_reason = "CONNECTION_ESTABLISHMENT_FAILED"
            raise
        details["connection_establishment_duration_ms"] = round(
            max(0.0, (time.perf_counter() - connect_started) * 1000), 6
        )
        self._connection = connection
        self._connection_generation += 1
        self._connected_monotonic = time.perf_counter()
        self._last_completed_monotonic = None
        self._requests_on_connection = 0
        self._state = PersistentConnectionState.READY
        details["connection_recreated"] = recreation_reason is not None
        if recreation_reason is not None:
            details["recreation_reason"] = recreation_reason
        self._pending_recreation_reason = None
        return connection, False

    def get(
        self,
        path: str,
        query: Mapping[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]:
        if path not in self.allowed_paths:
            raise ReadOnlyTransportError("endpoint is not in the read-only allow-list")
        if self.timeout_seconds <= 0 or self.maximum_bytes <= 0:
            raise ValueError("transport limits must be positive")
        target = f"{path}?{_urlencode(query)}"
        headers = {"Accept": "application/json,text/csv", "User-Agent": self.user_agent}
        if self.authorization:
            headers["Authorization"] = self.authorization
        started = datetime.now(UTC)
        started_monotonic = time.perf_counter()
        status: int | None = None
        payload = b""
        outcome = "FAILED"
        rate_limit = "NOT_OBSERVED"
        details: dict[str, Any] = {
            "sanitized_path": path,
            "connection_policy": HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL.value,
            "connection_reused": False,
            "connection_generation": self._connection_generation or None,
            "connection_recreated": False,
            "connection_state": self._state.value,
            "transport_timeout_seconds": self.timeout_seconds,
        }
        if self._request_chain_id is not None:
            details["request_chain_id"] = self._request_chain_id
        if "granularity" in query:
            details["granularity"] = query["granularity"]
        instrument = path.split("/instruments/", 1)[1].split("/", 1)[0] if "/instruments/" in path else None
        if instrument is not None:
            details["instrument"] = instrument
        try:
            with self._connection_lock:
                try:
                    connection, reused = self._establish(details)
                    details["connection_reused"] = reused
                    details["connection_generation"] = self._connection_generation
                    request_started = time.perf_counter()
                    if self._connected_monotonic is not None:
                        details["connection_age_ms"] = round(
                            max(0.0, (request_started - self._connected_monotonic) * 1000), 6
                        )
                    if self._last_completed_monotonic is not None:
                        details["connection_idle_duration_ms"] = round(
                            max(0.0, (request_started - self._last_completed_monotonic) * 1000), 6
                        )
                    details["requests_on_connection_before"] = self._requests_on_connection
                    self._state = PersistentConnectionState.IN_REQUEST
                    connection.request("GET", target, headers=headers)
                    response = connection.getresponse()
                    status = int(response.status)
                    get_header = getattr(response, "getheader", None)
                    provider_request_id = _safe_response_header(
                        (get_header("RequestID") or get_header("X-Request-ID"))
                        if callable(get_header)
                        else None
                    )
                    retry_after = _safe_response_header(
                        get_header("Retry-After") if callable(get_header) else None
                    )
                    connection_header = _safe_response_header(
                        get_header("Connection") if callable(get_header) else None
                    )
                    if provider_request_id is not None:
                        details["provider_request_id"] = provider_request_id
                    if retry_after is not None:
                        details["retry_after"] = retry_after
                    rate_limit = "OBSERVED" if status == 429 else "NOT_OBSERVED"
                    content_length: int | None = None
                    if callable(get_header):
                        raw_content_length = get_header("Content-Length")
                        if raw_content_length is not None:
                            try:
                                content_length = int(raw_content_length)
                            except (TypeError, ValueError) as exc:
                                raise http.client.HTTPException("invalid Content-Length") from exc
                            if content_length < 0:
                                raise http.client.HTTPException("invalid Content-Length")
                            if content_length > self.maximum_bytes:
                                details["failure_class"] = "RESPONSE_BYTE_BUDGET"
                                details["connection_invalidated_reason"] = "UNCONSUMED_RESPONSE_BODY"
                                self._invalidate("UNCONSUMED_RESPONSE_BODY")
                                raise ReadOnlyTransportError("response exceeded bounded byte budget")
                    payload = response.read(self.maximum_bytes + 1)
                    if len(payload) > self.maximum_bytes:
                        details["failure_class"] = "RESPONSE_BYTE_BUDGET"
                        details["connection_invalidated_reason"] = "UNCONSUMED_RESPONSE_BODY"
                        self._invalidate("UNCONSUMED_RESPONSE_BODY")
                        raise ReadOnlyTransportError("response exceeded bounded byte budget")
                    if content_length is not None and len(payload) != content_length:
                        raise http.client.IncompleteRead(payload, max(0, content_length - len(payload)))
                    self._requests_on_connection += 1
                    self._last_completed_monotonic = time.perf_counter()
                    details["requests_on_connection_after"] = self._requests_on_connection
                    server_close = connection_header is not None and connection_header.lower() == "close"
                    server_close = server_close or bool(getattr(response, "will_close", False))
                    details["server_directed_close"] = server_close
                    if server_close:
                        details["connection_invalidated_reason"] = "SERVER_DIRECTED_CLOSE"
                        self._invalidate("SERVER_DIRECTED_CLOSE")
                    else:
                        self._state = PersistentConnectionState.READY
                    if status >= 400:
                        details["failure_class"] = (
                            "UPSTREAM_GATEWAY_HTTP_STATUS" if status in {502, 503, 504} else "HTTP_STATUS"
                        )
                        raise ReadOnlyTransportError(f"provider returned HTTP {status}")
                    if 300 <= status < 400:
                        details["failure_class"] = "REDIRECT_REJECTED"
                        raise ReadOnlyTransportError("provider redirect rejected")
                    outcome = "SUCCESS"
                except NonRetryableCollectionError as exc:
                    reason = type(exc).__name__
                    details.update(failure_class=reason, connection_invalidated_reason=reason)
                    self._invalidate(reason)
                    raise
                except TimeoutError as exc:
                    details.update({"error_type": type(exc).__name__, "failure_class": "CLIENT_TIMEOUT"})
                    details["connection_invalidated_reason"] = "CLIENT_TIMEOUT"
                    self._invalidate("CLIENT_TIMEOUT")
                    raise ReadOnlyTransportError("provider request failed") from exc
                except (http.client.HTTPException, OSError) as exc:
                    details.update({"error_type": type(exc).__name__, "failure_class": "CLIENT_TRANSPORT"})
                    details["connection_invalidated_reason"] = type(exc).__name__[:80]
                    self._invalidate(type(exc).__name__[:80])
                    raise ReadOnlyTransportError("provider request failed") from exc
        finally:
            finished = datetime.now(UTC)
            details["connection_state"] = self._state.value
            details["request_duration_ms"] = round(
                max(0.0, (time.perf_counter() - started_monotonic) * 1000), 6
            )
            identity = {
                "provider": self.provider,
                "endpoint_class": endpoint_class,
                "started_at": iso(started),
                "finished_at": iso(finished),
                "nonce": uuid4().hex,
            }
            self._append_ledger(
                {
                    "request_id": sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest(),
                    "provider": self.provider,
                    "endpoint_class": endpoint_class,
                    "http_method": "GET",
                    "started_at": iso(started),
                    "finished_at": iso(finished),
                    "outcome": outcome,
                    "status_code": status,
                    "record_count": 0,
                    "bytes_received": len(payload),
                    "retry_count": retry_count,
                    "rate_limit_state": rate_limit,
                    "estimated_expenditure_usd": "0",
                    "data_quality": "PENDING_PARSE" if outcome == "SUCCESS" else "UNAVAILABLE",
                    "details": details,
                }
            )
        return payload, status or 0

    def close(self) -> None:
        with self._connection_lock:
            if self._state is PersistentConnectionState.CLOSED:
                return
            connection = self._connection
            self._connection = None
            self._pending_recreation_reason = None
            self._connected_monotonic = None
            self._last_completed_monotonic = None
            self._requests_on_connection = 0
            self._state = PersistentConnectionState.CLOSED
            if connection is not None:
                try:
                    connection.close()
                except OSError:
                    pass


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _decimal(value: object) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("provider returned invalid numeric text") from exc
    if not result.is_finite():
        raise ValueError("provider returned non-finite numeric text")
    return result


class OandaPracticeCandlesProvider:
    """Completed OANDA practice M5 candles with authentic M/B/A components."""

    provider_id = "OANDA_PRACTICE_CANDLES"
    minimum_interval_seconds = 60.0
    mappings: ClassVar[dict[str, str]] = {"XAU_USD": "XAUUSD", "XAG_USD": "XAGUSD"}

    def __init__(
        self,
        token: str,
        *,
        count: int = 48,
        transport: ReadOnlyHttpsTransport | None = None,
        connection_policy: HttpsConnectionPolicy | str = HttpsConnectionPolicy.PER_REQUEST,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not token or token != token.strip():
            raise ValueError("OANDA token must be supplied through secure configuration")
        if not 1 <= count <= 500:
            raise ValueError("OANDA candle request count must be bounded")
        try:
            policy = HttpsConnectionPolicy(connection_policy)
        except ValueError as exc:
            raise ValueError("unsupported HTTPS connection policy") from exc
        if transport is not None and policy is not HttpsConnectionPolicy.PER_REQUEST:
            raise ValueError("an injected transport cannot also select a connection policy")
        self.count = count
        self.clock = clock
        if transport is not None:
            self.transport = transport
        else:
            transport_type = (
                PersistentReadOnlyHttpsTransport
                if policy is HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
                else ReadOnlyHttpsTransport
            )
            self.transport = transport_type(
                provider=self.provider_id,
                allowed_host=OANDA_PRACTICE_HOST,
                allowed_paths=frozenset(f"/v3/instruments/{symbol}/candles" for symbol in self.mappings),
                authorization=f"Bearer {token}",
            )

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        begin_chain = getattr(self.transport, "begin_request_chain", None)
        if callable(begin_chain):
            begin_chain(run_id)
        cutoff = utc(as_of)
        state = json.loads(cursor) if cursor else {}
        latest = dict(state.get("latest", {}))
        observations: list[ObservationRecord] = []
        statuses: list[str] = []
        for symbol, canonical in self.mappings.items():
            payload, _ = self.transport.get(
                f"/v3/instruments/{symbol}/candles",
                {"count": str(self.count), "granularity": "M5", "price": "MBA", "smooth": "false"},
                endpoint_class=f"INSTRUMENT_CANDLES_{symbol}",
            )
            document = json.loads(payload)
            candles = document.get("candles")
            if not isinstance(candles, list):
                raise TypeError("OANDA response does not contain a candle list")
            parsed = 0
            for candle in candles:
                if not candle.get("complete"):
                    continue
                source_time = _parse_timestamp(str(candle["time"]))
                if source_time > cutoff:
                    continue
                mid = candle.get("mid") or {}
                bid = candle.get("bid") or {}
                ask = candle.get("ask") or {}
                if not all(component.get("c") is not None for component in (mid, bid, ask)):
                    raise ValueError("OANDA MBA candle is incomplete")
                signature = sha256(json.dumps(candle, sort_keys=True).encode()).hexdigest()
                key = source_time.isoformat()
                if latest.get(symbol, {}).get(key) == signature:
                    continue
                receipt = utc(self.clock())
                freshness = max(0, int((receipt - source_time).total_seconds()))
                quality = DataQuality.QUALIFIED if freshness <= 900 else DataQuality.STALE
                status = MarketStatus.OPEN if freshness <= 900 else MarketStatus.CLOSED
                observations.append(
                    ObservationRecord(
                        instrument=canonical,
                        source=self.provider_id,
                        source_symbol=symbol,
                        source_timestamp=source_time,
                        receipt_timestamp=receipt,
                        first_available_timestamp=receipt,
                        timeframe="M5",
                        price_basis="MID_CANDLE_WITH_BID_ASK_CLOSE",
                        value=_decimal(mid["c"]),
                        unit="USD_PER_TROY_OUNCE",
                        currency="USD",
                        bid=_decimal(bid["c"]),
                        ask=_decimal(ask["c"]),
                        open=_decimal(mid["o"]),
                        high=_decimal(mid["h"]),
                        low=_decimal(mid["l"]),
                        close=_decimal(mid["c"]),
                        volume=_decimal(candle.get("volume", 0)),
                        market_status=status,
                        freshness_seconds=freshness,
                        quality=quality,
                        quality_flags=(
                            "COMPLETED_CANDLE",
                            "CANDLE_TIMESTAMP_IS_INTERVAL_START",
                            "VOLUME_IS_PROVIDER_PRICE_COUNT_NOT_CENTRALIZED_VOLUME",
                            "MID_NOT_EXECUTABLE_PRICE",
                            "RETROSPECTIVELY_RECOVERED",
                        ),
                        collection_run_id=run_id,
                    )
                )
                latest.setdefault(symbol, {})[key] = signature
                parsed += 1
            self.transport.finish_request(
                record_count=parsed,
                data_quality="QUALIFIED" if parsed else "NO_CHANGE",
            )
            statuses.append("AVAILABLE" if candles else "UNAVAILABLE")
        compact = {symbol: dict(sorted(values.items())[-self.count :]) for symbol, values in latest.items()}
        closed = bool(observations) and all(row.market_status is MarketStatus.CLOSED for row in observations)
        return ProviderBatch(
            provider_id=self.provider_id,
            observations=tuple(observations),
            next_cursor=json.dumps({"latest": compact}, sort_keys=True, separators=(",", ":")),
            source_status="CLOSED" if closed else ("AVAILABLE" if "AVAILABLE" in statuses else "UNAVAILABLE"),
            gap_reason="MARKET_CLOSED" if closed else None,
        )

    def begin_collection_attempt(self, *, run_id: str, attempt_number: int) -> None:
        begin_attempt = getattr(self.transport, "begin_collection_attempt", None)
        if callable(begin_attempt):
            begin_attempt(run_id=run_id, attempt_number=attempt_number)

    def drain_request_ledger(self) -> tuple[dict[str, Any], ...]:
        return self.transport.drain_request_ledger()


class FederalReserveDdpProvider:
    """Official delayed daily H.10/H.15 observations from the Board DDP."""

    minimum_interval_seconds = 21_600.0

    def __init__(
        self,
        release: str,
        *,
        transport: ReadOnlyHttpsTransport | None = None,
        last_observations: int = 20,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if release not in {"H10", "H15"}:
            raise ValueError("only qualified H10 and H15 releases are supported")
        self.release = release
        self.provider_id = f"FEDERAL_RESERVE_BOARD_{release}"
        self.package = H10_PACKAGE if release == "H10" else H15_PACKAGE
        self.last_observations = last_observations
        self.clock = clock
        self.series = (
            {"JRXWTFB_N.B": ("USD_INDEX_PROXY_FED_BROAD", "INDEX_1997_JAN_100")}
            if release == "H10"
            else {
                "RIFLGFCY02_N.B": ("US02Y", "PERCENT_PER_YEAR"),
                "RIFLGFCY10_N.B": ("US10Y", "PERCENT_PER_YEAR"),
            }
        )
        self.transport = transport or ReadOnlyHttpsTransport(
            provider=self.provider_id,
            allowed_host=FEDERAL_RESERVE_HOST,
            allowed_paths=frozenset({"/datadownload/Output.aspx"}),
        )

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        cutoff = utc(as_of)
        payload, _ = self.transport.get(
            "/datadownload/Output.aspx",
            {
                "rel": self.release,
                "series": self.package,
                "lastObs": str(self.last_observations),
                "from": "",
                "to": "",
                "filetype": "csv",
                "label": "include",
                "layout": "seriescolumn",
            },
            endpoint_class=f"DDP_{self.release}_DAILY",
        )
        rows = list(csv.reader(StringIO(payload.decode("utf-8-sig"))))
        header_index = next(
            (index for index, row in enumerate(rows) if row and row[0] == "Time Period"), None
        )
        if header_index is None:
            raise ValueError("Federal Reserve CSV lacks Time Period header")
        header = rows[header_index]
        indexes = {name: header.index(name) for name in self.series}
        previous = json.loads(cursor).get("values", {}) if cursor else {}
        current = dict(previous)
        observations: list[ObservationRecord] = []
        missing_dates = 0
        receipt = utc(self.clock())
        for row in rows[header_index + 1 :]:
            if not row or not row[0]:
                continue
            source_time = datetime.fromisoformat(row[0]).replace(tzinfo=UTC)
            if source_time > cutoff:
                continue
            for source_symbol, (instrument, unit) in self.series.items():
                raw = row[indexes[source_symbol]].strip()
                if raw in {"", "ND"}:
                    missing_dates += 1
                    continue
                key = f"{source_symbol}:{row[0]}"
                revision = key in previous and previous[key] != raw
                if previous.get(key) == raw:
                    continue
                flags = [
                    "DELAYED_OFFICIAL_DAILY_SERIES",
                    "FIRST_AVAILABLE_CONSERVATIVELY_SET_TO_RECEIPT",
                    "NOT_INTRADAY",
                    "FEDERAL_RESERVE_BOARD_SOURCE",
                ]
                if revision:
                    flags.append("REVISION_OBSERVED")
                observations.append(
                    ObservationRecord(
                        instrument=instrument,
                        source=self.provider_id,
                        source_symbol=source_symbol,
                        source_timestamp=source_time,
                        receipt_timestamp=receipt,
                        first_available_timestamp=receipt,
                        timeframe="D1",
                        price_basis="OFFICIAL_DAILY_VALUE",
                        value=_decimal(raw),
                        unit=unit,
                        currency=None,
                        market_status=MarketStatus.UNKNOWN,
                        freshness_seconds=max(0, int((receipt - source_time).total_seconds())),
                        quality=DataQuality.PARTIAL,
                        quality_flags=tuple(flags),
                        collection_run_id=run_id,
                    )
                )
                current[key] = raw
        self.transport.finish_request(
            record_count=len(observations),
            data_quality="PARTIAL_DELAYED_OFFICIAL",
        )
        compact = dict(sorted(current.items())[-(self.last_observations * len(self.series)) :])
        return ProviderBatch(
            provider_id=self.provider_id,
            observations=tuple(observations),
            next_cursor=json.dumps({"values": compact}, sort_keys=True, separators=(",", ":")),
            source_status="AVAILABLE",
            gap_reason=("OFFICIAL_ND_ROWS_PRESENT" if missing_dates else None),
        )

    def drain_request_ledger(self) -> tuple[dict[str, Any], ...]:
        return self.transport.drain_request_ledger()


__all__ = [
    "FEDERAL_RESERVE_HOST",
    "H10_PACKAGE",
    "H15_PACKAGE",
    "OANDA_PRACTICE_HOST",
    "FederalReserveDdpProvider",
    "HttpsConnectionPolicy",
    "OandaPracticeCandlesProvider",
    "PersistentConnectionState",
    "PersistentReadOnlyHttpsTransport",
    "ReadOnlyHttpsTransport",
    "ReadOnlyTransportError",
]
