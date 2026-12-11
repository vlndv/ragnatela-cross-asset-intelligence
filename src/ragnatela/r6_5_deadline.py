"""V6 deadline checks at the synchronous TLS-write boundary, with durable evidence."""

from __future__ import annotations

import http.client
import io
import json
import math
import os
import select
import ssl
import threading
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from ragnatela.canonical import canonical_json_bytes
from ragnatela.live_providers import HttpsConnectionPolicy, ReadOnlyTransportError, _urlencode
from ragnatela.observatory_contracts import NonRetryableCollectionError
from ragnatela.ownership import OwnershipLostError
from ragnatela.r6_5_live_ab import (
    R65_ALLOWED_PATHS,
    R65_MAX_ATTEMPTS_PER_COLLECTION,
    R65_MAX_GET_ATTEMPTS,
    R65_QUERY,
    BudgetedABTransport,
    ReadOnlyTransportContract,
)

DEADLINE_POLICY = "MONOTONIC_SYNC_TLS_WRITE_GUARD_WITH_DURABLE_UNCERTAINTY_V6"
V7_DEADLINE_POLICY = "BOUNDED_APPLICATION_TLS_WRITE_WITH_DURABLE_UNCERTAINTY_V7"
JOURNAL_SCHEMA = "RAGNATELA_R6_5_5_GET_WRITE_JOURNAL_V1"
V7_JOURNAL_SCHEMA = "RAGNATELA_R6_5_5_GET_WRITE_JOURNAL_V2"
_POLICIES = {
    p.value for p in (HttpsConnectionPolicy.PER_REQUEST, HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL)
}
_TERMINALS = {"WRITTEN", "NOT_SENT", "TRANSMISSION_UNCERTAIN"}


class DeadlineReached(ReadOnlyTransportError, NonRetryableCollectionError):
    pass


class OwnerStop(ReadOnlyTransportError, NonRetryableCollectionError):
    pass


class TransmissionUncertain(ReadOnlyTransportError, NonRetryableCollectionError):
    pass


class DeadlineBudgetExhausted(ReadOnlyTransportError, NonRetryableCollectionError):
    pass


class DeadlineJournalError(ReadOnlyTransportError, NonRetryableCollectionError):
    pass


@dataclass(frozen=True, slots=True)
class TransmissionDeadline:
    cutoff: float
    monotonic: Callable[[], float]
    stop_requested: Callable[[], bool] | None = None
    check_owner: Callable[[], None] | None = None

    def remaining(self) -> float:
        reading = self.monotonic()
        if not math.isfinite(reading) or not math.isfinite(self.cutoff):
            raise DeadlineReached("monotonic deadline evidence is invalid")
        return self.cutoff - reading

    def require_open(self) -> float:
        if self.check_owner is not None:
            self.check_owner()
        if self.stop_requested is not None and self.stop_requested():
            raise OwnerStop("owner stop observed before further HTTPS work")
        remaining = self.remaining()
        if remaining <= 0:
            raise DeadlineReached("immutable monotonic deadline reached before TLS write")
        return remaining


@dataclass(slots=True)
class _Attempt:
    sequence: int
    path: str
    write_calls: int = 0
    confirmed_bytes: int = 0
    request_complete: bool = False
    send_entered: bool = False


class HardDeadlineBudget:
    """Durably reserve before transport work, then account actual write outcomes.

    A reservation without a durable terminal state is charged conservatively on
    recovery. A definite NOT_SENT terminal is neither confirmed nor charged.
    """

    def __init__(
        self,
        path: Path,
        deadline: TransmissionDeadline,
        *,
        binding: str,
        restore: bool = False,
        v7: bool = False,
    ) -> None:
        self.path = path
        self.deadline = deadline
        self.v7 = v7
        self._header = {
            "kind": "header",
            "schema": V7_JOURNAL_SCHEMA if v7 else JOURNAL_SCHEMA,
            "binding": binding,
        }
        self._states: dict[int, str] = {}
        self._lock = threading.Lock()
        self._failed = False
        self._closed = False
        if restore:
            self._restore()
        else:
            self._append(self._header, mode="xb")

    def _append(self, event: dict, *, mode: str = "ab") -> None:
        try:
            with self.path.open(mode) as stream:
                stream.write(canonical_json_bytes(event) + b"\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            self._failed = True
            raise DeadlineJournalError("durable transmission evidence could not be persisted") from exc

    def _restore(self) -> None:
        try:
            raw = self.path.read_bytes()
            if not raw.endswith(b"\n"):
                raise ValueError("truncated journal")
            records = iter(raw.splitlines())
            if json.loads(next(records)) != self._header:
                raise ValueError("journal run/deadline binding differs")
            charged = 0
            for line in records:
                row = json.loads(line)
                number, state = row["sequence"], row["kind"]
                if type(number) is not int or number < 1:
                    raise ValueError("invalid sequence")
                if state == "RESERVED":
                    if (
                        number != len(self._states) + 1
                        or row["policy"] not in _POLICIES
                        or (
                            self.v7 and self._states.get(number - 1) in {"RESERVED", "TRANSMISSION_UNCERTAIN"}
                        )
                        or (
                            row["path"] not in R65_ALLOWED_PATHS
                            or type(row["attempt"]) is not int
                            or row["attempt"] not in range(R65_MAX_ATTEMPTS_PER_COLLECTION)
                        )
                    ):
                        raise ValueError("invalid reservation")
                    charged += 1
                elif state not in _TERMINALS or self._states.get(number) != "RESERVED":
                    raise ValueError("invalid journal transition")
                else:
                    if type(row["write_calls"]) is not int or type(row["confirmed_bytes"]) is not int:
                        raise ValueError("invalid write evidence")
                    writes, size = row["write_calls"], row["confirmed_bytes"]
                    if min(writes, size) < 0 or (state == "NOT_SENT") != (writes == 0):
                        raise ValueError("inconsistent terminal evidence")
                    if (state == "WRITTEN" and size < 1) or (state == "NOT_SENT" and size):
                        raise ValueError("inconsistent byte evidence")
                    if state == "NOT_SENT":
                        charged -= 1
                if charged > R65_MAX_GET_ATTEMPTS:
                    raise ValueError("journal exceeds the frozen GET ceiling")
                self._states[number] = state
        except (OSError, StopIteration, KeyError, TypeError, ValueError) as exc:
            raise DeadlineJournalError("cannot restore complete, bound transmission evidence") from exc

    @property
    def used(self) -> int:
        with self._lock:
            return sum(value != "NOT_SENT" for value in self._states.values())

    def seal(self) -> None:
        """Disable admission before shutdown starts, even if time remains."""
        with self._lock:
            self._closed = True

    def anchor(self) -> dict[str, int | str]:
        with self._lock:
            if self._failed:
                raise DeadlineJournalError("cannot anchor a failed journal append")
            raw = self.path.read_bytes()
            return {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}

    def verify_prefix(self, anchor: object) -> None:
        raw = self.path.read_bytes()
        if not isinstance(anchor, dict):
            raise DeadlineJournalError("V7 checkpoint has no journal anchor")
        size = anchor.get("bytes")
        if (
            type(size) is not int
            or not 0 < size <= len(raw)
            or raw[size - 1 : size] != b"\n"
            or sha256(raw[:size]).hexdigest() != anchor.get("sha256")
        ):
            raise DeadlineJournalError("V7 journal is not an extension of the durable checkpoint")

    def summary(self) -> dict[str, int]:
        with self._lock:
            confirmed = list(self._states.values()).count("WRITTEN")
            uncertain = sum(
                value in {"TRANSMISSION_UNCERTAIN", "RESERVED"} for value in self._states.values()
            )
            return {
                "confirmed_http_writes": confirmed,
                "uncertain_or_unresolved_writes": uncertain,
                "definitely_not_sent": list(self._states.values()).count("NOT_SENT"),
                "conservatively_charged_gets": confirmed + uncertain,
            }

    def reserve(self, policy: HttpsConnectionPolicy, path: str, attempt: int) -> _Attempt:
        if path not in R65_ALLOWED_PATHS or policy.value not in _POLICIES:
            raise ReadOnlyTransportError("GET is outside the frozen route and transport scope")
        if type(attempt) is not int or attempt not in range(R65_MAX_ATTEMPTS_PER_COLLECTION):
            raise ReadOnlyTransportError("GET is outside the frozen retry scope")
        with self._lock:
            self.deadline.require_open()
            if self._failed or self._closed:
                raise DeadlineJournalError("transmission evidence is not writable")
            if self.v7 and any(s in {"RESERVED", "TRANSMISSION_UNCERTAIN"} for s in self._states.values()):
                raise TransmissionUncertain("a previous GET is unresolved; no further admission")
            if sum(value != "NOT_SENT" for value in self._states.values()) >= R65_MAX_GET_ATTEMPTS:
                raise DeadlineBudgetExhausted("480 GET charges already consumed")
            number = len(self._states) + 1
            self._append(
                {
                    "kind": "RESERVED",
                    "sequence": number,
                    "policy": policy.value,
                    "path": path,
                    "attempt": attempt,
                }
            )
            self._states[number] = "RESERVED"
        return _Attempt(number, path)

    def finish(self, attempt: _Attempt, reason: str, *, cause: str | None = None) -> None:
        state = (
            "WRITTEN"
            if attempt.request_complete
            else "TRANSMISSION_UNCERTAIN"
            if attempt.write_calls
            else "NOT_SENT"
        )
        with self._lock:
            if self.v7 and (self._failed or self._states.get(attempt.sequence) == "WRITTEN"):
                # A completed write is already durable before response handling, or the failed
                # journal must be left alone for conservative recovery.
                return
            if self._states.get(attempt.sequence) != "RESERVED":
                raise DeadlineJournalError("transmission reservation cannot be finalized twice")
            self._append(
                {
                    "kind": state,
                    "sequence": attempt.sequence,
                    "reason": reason,
                    "write_calls": attempt.write_calls,
                    "confirmed_bytes": attempt.confirmed_bytes,
                    **({"cause": cause} if self.v7 and cause is not None else {}),
                }
            )
            self._states[attempt.sequence] = state


class DeadlineHTTPSConnection(http.client.HTTPSConnection):
    """An explicit connect and guarded nonblocking TLS writes for one bodyless GET."""

    def __init__(
        self,
        host: str,
        timeout: float,
        *,
        scope: ContextVar[_Attempt | None],
        deadline: TransmissionDeadline,
        context: ssl.SSLContext,
    ) -> None:
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("verified TLS is mandatory at the V6 write boundary")
        super().__init__(host, timeout=timeout, context=context)
        self._scope = scope
        self._deadline = deadline
        self._request_active = False
        self._bounded_io = False

    def set_tunnel(self, *args, **kwargs) -> None:
        raise ReadOnlyTransportError("tunneling is outside the V6 direct HTTPS scope")

    def connect(self) -> None:
        if self._scope.get() is None:
            raise ReadOnlyTransportError("HTTPS connection has no frozen GET reservation")
        self._deadline.require_open()
        super().connect()
        try:
            self._deadline.require_open()
        except DeadlineReached:
            self.close()
            raise

    def request(self, method, url, body=None, headers=None, *, encode_chunked=False) -> None:
        attempt = self._scope.get()
        if (
            attempt is None
            or self._request_active
            or attempt.send_entered
            or (
                method != "GET"
                or url != f"{attempt.path}?{_urlencode(R65_QUERY)}"
                or body is not None
                or encode_chunked
            )
        ):
            raise ReadOnlyTransportError("request is not a single reserved, bodyless, frozen GET")
        self._request_active = True
        try:
            super().request(method, url, headers={} if headers is None else headers)
            if not attempt.request_complete:
                raise TransmissionUncertain("GET did not produce a confirmed TLS write")
        finally:
            self._request_active = False

    def send(self, data) -> None:
        attempt = self._scope.get()
        if (
            not self._request_active
            or attempt is None
            or attempt.send_entered
            or not (isinstance(data, bytes) and data.startswith(b"GET ") and data.endswith(b"\r\n\r\n"))
        ):
            raise ReadOnlyTransportError("refused an additional or unbound HTTP write")
        attempt.send_entered = True
        if self.sock is None:
            self.connect()
        sock = self.sock
        if sock is None:
            raise ReadOnlyTransportError("TLS connection is unavailable")
        old_timeout = sock.gettimeout()
        sock.setblocking(False)
        try:
            self._write_headers(sock, data, attempt)
        finally:
            # Preserve the frozen response socket timeout. No re-connect/re-send here.
            try:
                sock.settimeout(old_timeout)
            except OSError as exc:
                self.close()
                if attempt.write_calls and not (self._bounded_io and attempt.request_complete):
                    raise TransmissionUncertain("failed to restore TLS socket state after write") from exc
                raise

    def _write_headers(self, sock, data: bytes, attempt: _Attempt) -> None:
        remaining = memoryview(data)
        send = sock.send
        operation_end = self._deadline.monotonic() + float(self.timeout)
        try:
            while remaining:
                if self._deadline.monotonic() >= operation_end:
                    raise TimeoutError("TLS write operation timed out")
                # No connection establishment, durable I/O, or wait is allowed
                # between this check and the synchronous nonblocking write call.
                self._deadline.require_open()
                attempt.write_calls += 1
                try:
                    count = send(remaining)
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError) as wait:
                    bound = min(self._deadline.require_open(), operation_end - self._deadline.monotonic())
                    if bound <= 0:
                        raise TimeoutError("TLS write readiness timed out") from wait
                    if self._bounded_io:
                        bound = min(bound, 0.25)
                    reading = isinstance(wait, ssl.SSLWantReadError)
                    select.select([sock] if reading else [], [] if reading else [sock], [], bound)
                    continue
                if not 0 < count <= len(remaining):
                    raise OSError("TLS write returned an invalid byte count")
                attempt.confirmed_bytes += count
                # If the call straddled the boundary, its start/on-wire time
                # is uncertain even if the socket reported a complete write.
                self._deadline.require_open()
                remaining = remaining[count:]
            attempt.request_complete = True
        except (DeadlineReached, OwnerStop, OSError) as exc:
            if attempt.write_calls:
                raise TransmissionUncertain("TLS write status is uncertain; no replay") from exc
            raise


class _CutoffReader(io.RawIOBase):
    """Bound every actual response read, including slow-drip headers and bodies."""

    def __init__(self, sock, deadline: TransmissionDeadline) -> None:
        self._sock = sock
        self._deadline = deadline
        self._raw = sock.makefile("rb", buffering=0)
        self._timeout = sock.gettimeout()

    def readable(self) -> bool:
        return True

    def readinto(self, buffer):
        bound = self._deadline.require_open()
        self._sock.settimeout(min(self._timeout, bound))
        try:
            result = self._raw.readinto(buffer)
        finally:
            self._sock.settimeout(self._timeout)
            self._deadline.require_open()
        return result

    def close(self) -> None:
        try:
            self._raw.close()
        finally:
            super().close()


class _ResponseSocket:
    def __init__(self, sock, deadline: TransmissionDeadline) -> None:
        self._sock = sock
        self._deadline = deadline

    def makefile(self, mode):
        if mode != "rb":
            raise ValueError("response socket requires binary reading")
        return io.BufferedReader(_CutoffReader(self._sock, self._deadline))


class V7DeadlineHTTPSConnection(DeadlineHTTPSConnection):
    """Separate TCP and TLS gates, and persist local write completion before reading."""

    def __init__(self, *args, budget: HardDeadlineBudget, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._budget = budget
        self._bounded_io = True

    def connect(self) -> None:
        if self._scope.get() is None:
            raise ReadOnlyTransportError("HTTPS connection has no frozen GET reservation")
        original = self.timeout
        self.timeout = min(original, self._deadline.require_open())
        try:
            http.client.HTTPConnection.connect(self)
            self.sock.settimeout(min(original, self._deadline.require_open()))
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
            self._deadline.require_open()
            self.sock.settimeout(original)
        except BaseException:
            self.close()
            raise
        finally:
            self.timeout = original

    def _write_headers(self, sock, data: bytes, attempt: _Attempt) -> None:
        try:
            super()._write_headers(sock, data, attempt)
        except (NonRetryableCollectionError, OwnershipLostError):
            raise
        except Exception as exc:
            if attempt.write_calls:
                raise TransmissionUncertain("unexpected failure at TLS write; no replay") from exc
            raise
        self._budget.finish(attempt, "LOCAL_WRITE_COMPLETE")

    def response_class(self, sock, *args, **kwargs):
        self._deadline.require_open()
        return http.client.HTTPResponse(_ResponseSocket(sock, self._deadline), *args, **kwargs)


class HardDeadlineTransport(BudgetedABTransport):
    """Bind each provider GET to its unique durable reservation and guarded connection."""

    def __init__(
        self,
        delegate: ReadOnlyTransportContract,
        *,
        policy: HttpsConnectionPolicy,
        budget: HardDeadlineBudget,
    ) -> None:
        self.transport = delegate
        self.policy = policy
        self.budget = budget
        self._attempt_number = 0
        self._scope: ContextVar[_Attempt | None] = ContextVar("v6_get_reservation", default=None)

    def connection(self, host: str, timeout: float) -> DeadlineHTTPSConnection:
        options = {
            "scope": self._scope,
            "deadline": self.budget.deadline,
            "context": ssl.create_default_context(),
        }
        if self.budget.v7:
            return V7DeadlineHTTPSConnection(host, timeout, budget=self.budget, **options)
        return DeadlineHTTPSConnection(host, timeout, **options)

    def begin_collection_attempt(self, *, run_id: str, attempt_number: int) -> None:
        self.budget.deadline.require_open()
        super().begin_collection_attempt(run_id=run_id, attempt_number=attempt_number)

    def get(
        self,
        path: str,
        query: Mapping[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]:
        if dict(query) != R65_QUERY:
            raise ReadOnlyTransportError("request parameters differ from frozen V6 scope")
        attempt = self.budget.reserve(self.policy, path, self._attempt_number)
        token = self._scope.set(attempt)
        reason = "RESPONSE_RETURNED"
        cause = None
        try:
            response = self.transport.get(
                path, query, endpoint_class=endpoint_class, retry_count=self._attempt_number
            )
            if not attempt.request_complete:
                raise TransmissionUncertain("unconfirmed request boundary")
            return response
        except BaseException as exc:
            reason = type(exc).__name__
            if exc.__cause__ is not None:
                cause = type(exc.__cause__).__name__
            if (
                isinstance(exc, Exception)
                and attempt.write_calls
                and not attempt.request_complete
                and not isinstance(exc, (NonRetryableCollectionError, OwnershipLostError))
            ):
                reason = "TransmissionUncertain"
                cause = type(exc).__name__
                raise TransmissionUncertain("unexpected failure after TLS write entry; no replay") from exc
            raise
        finally:
            self._scope.reset(token)
            self.budget.finish(attempt, reason, cause=cause)
