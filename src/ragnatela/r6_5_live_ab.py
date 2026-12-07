"""Receipt-gated R6.5 live transport A/B protocol primitives.

This module prepares and validates a future experiment.  It contains no
credential retrieval and no command that starts provider traffic.
"""

from __future__ import annotations

import math
import statistics
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol

from ragnatela.canonical import canonical_json_bytes
from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.live_providers import HttpsConnectionPolicy, ReadOnlyTransportError

R65_PROTOCOL_ID = "RAGNATELA_R6_5_LIVE_TRANSPORT_AB_V1"
R65_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_OWNER_AUTHORIZATION_V1"
R65_AUTHORIZATION_PENDING = "PENDING_OWNER_DECISION"
R65_AUTHORIZATION_GRANTED = "AUTHORIZED"
R65_CREDENTIAL_SOURCE = "WINDOWS_CREDENTIAL_MANAGER:RAGNATELA/OANDA/PRACTICE"
R65_PROVIDER_ID = "OANDA_PRACTICE_CANDLES"
R65_SYMBOLS = ("XAU_USD", "XAG_USD")
R65_TIMEFRAME = "M5"
R65_CANDLE_COUNT = 48
R65_ALLOWED_PATHS = tuple(f"/v3/instruments/{symbol}/candles" for symbol in R65_SYMBOLS)
R65_QUERY = {
    "count": str(R65_CANDLE_COUNT),
    "granularity": R65_TIMEFRAME,
    "price": "MBA",
    "smooth": "false",
}
R65_CONTROL = HttpsConnectionPolicy.PER_REQUEST
R65_EXPERIMENTAL = HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL
R65_DURATION_SECONDS = 1_800
R65_BLOCK_SECONDS = 60
R65_BLOCK_COUNT = 30
R65_SCHEDULED_GETS = R65_BLOCK_COUNT * 2 * len(R65_SYMBOLS)
R65_MAX_ATTEMPTS_PER_COLLECTION = 4
R65_MAX_GET_ATTEMPTS = R65_SCHEDULED_GETS * R65_MAX_ATTEMPTS_PER_COLLECTION
R65_RETRY_DELAYS_SECONDS = (1.0, 2.0, 4.0)
R65_CIRCUIT_FAILURE_THRESHOLD = 5
R65_CIRCUIT_RESET_SECONDS = 300.0
R65_SOCKET_TIMEOUT_SECONDS = 10.0
R65_EXPENDITURE_CEILING_USD = Decimal(0)
R65_TRADING_AUTHORITY = "NONE"


class RequestBudgetExceeded(ReadOnlyTransportError):
    """A GET was refused before transmission because the receipt ceiling was reached."""


class AuthorizationError(PermissionError):
    pass


def _is_sha(value: str) -> bool:
    return len(value) == 40 and all(character in "0123456789abcdef" for character in value)


def root_identity(path: Path) -> str:
    resolved = str(Path(path).expanduser().resolve()).casefold()
    return sha256(resolved.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ScheduledArm:
    block: int
    offset_seconds: int
    position: int
    policy: HttpsConnectionPolicy


@dataclass(frozen=True, slots=True)
class R65Protocol:
    candidate_commit: str
    candidate_tree: str
    duration_seconds: int = R65_DURATION_SECONDS
    block_seconds: int = R65_BLOCK_SECONDS
    block_count: int = R65_BLOCK_COUNT
    maximum_total_get_attempts: int = R65_MAX_GET_ATTEMPTS

    def __post_init__(self) -> None:
        if not _is_sha(self.candidate_commit) or not _is_sha(self.candidate_tree):
            raise ValueError("candidate commit and tree must be lowercase 40-character Git SHAs")
        expected = (
            R65_DURATION_SECONDS,
            R65_BLOCK_SECONDS,
            R65_BLOCK_COUNT,
            R65_MAX_GET_ATTEMPTS,
        )
        observed = (
            self.duration_seconds,
            self.block_seconds,
            self.block_count,
            self.maximum_total_get_attempts,
        )
        if observed != expected:
            raise ValueError("R6.5 V1 protocol constants are immutable")

    def schedule(self) -> tuple[ScheduledArm, ...]:
        result: list[ScheduledArm] = []
        for block in range(1, self.block_count + 1):
            order = (R65_CONTROL, R65_EXPERIMENTAL)
            if block % 2 == 0:
                order = tuple(reversed(order))
            for position, policy in enumerate(order, start=1):
                result.append(
                    ScheduledArm(
                        block=block,
                        offset_seconds=(block - 1) * self.block_seconds,
                        position=position,
                        policy=policy,
                    )
                )
        return tuple(result)

    def payload(self) -> dict[str, Any]:
        return {
            "protocol": R65_PROTOCOL_ID,
            "candidate_commit": self.candidate_commit,
            "candidate_tree": self.candidate_tree,
            "provider": R65_PROVIDER_ID,
            "symbols": list(R65_SYMBOLS),
            "paths": list(R65_ALLOWED_PATHS),
            "timeframe": R65_TIMEFRAME,
            "candle_count": R65_CANDLE_COUNT,
            "query": dict(R65_QUERY),
            "control": R65_CONTROL.value,
            "experimental": R65_EXPERIMENTAL.value,
            "schedule": [
                {
                    "block": row.block,
                    "offset_seconds": row.offset_seconds,
                    "position": row.position,
                    "policy": row.policy.value,
                }
                for row in self.schedule()
            ],
            "duration_seconds": self.duration_seconds,
            "block_seconds": self.block_seconds,
            "block_count": self.block_count,
            "scheduled_gets_without_retries": R65_SCHEDULED_GETS,
            "maximum_total_get_attempts": self.maximum_total_get_attempts,
            "maximum_attempts_per_collection": R65_MAX_ATTEMPTS_PER_COLLECTION,
            "retry_delays_seconds": list(R65_RETRY_DELAYS_SECONDS),
            "circuit_failure_threshold": R65_CIRCUIT_FAILURE_THRESHOLD,
            "circuit_reset_seconds": R65_CIRCUIT_RESET_SECONDS,
            "socket_timeout_seconds": R65_SOCKET_TIMEOUT_SECONDS,
            "timeout_semantics": "PER_SOCKET_OPERATION_NOT_TOTAL_WALL_CLOCK",
            "expenditure_ceiling_usd": "0",
            "trading_execution_authority": R65_TRADING_AUTHORITY,
            "live_status": "R6_5_LIVE_AB_NOT_AUTHORIZED",
        }

    @property
    def fingerprint(self) -> str:
        return sha256(canonical_json_bytes(self.payload())).hexdigest()


@dataclass(frozen=True, slots=True)
class BudgetEvent:
    sequence: int
    policy: str
    path: str
    instrument: str
    attempt_number: int
    retry: bool


class RequestBudget:
    """Thread-safe fail-before-send accounting for every possible provider GET."""

    def __init__(self, maximum: int) -> None:
        if maximum != R65_MAX_GET_ATTEMPTS:
            raise ValueError("request ceiling must equal the frozen R6.5 V1 ceiling")
        self.maximum = maximum
        self._events: list[BudgetEvent] = []
        self._lock = threading.Lock()

    @property
    def used(self) -> int:
        with self._lock:
            return len(self._events)

    @property
    def remaining(self) -> int:
        return self.maximum - self.used

    def authorize(
        self,
        *,
        policy: HttpsConnectionPolicy,
        path: str,
        attempt_number: int,
    ) -> BudgetEvent:
        if path not in R65_ALLOWED_PATHS:
            raise ReadOnlyTransportError("R6.5 endpoint is outside the frozen allow-list")
        if policy not in {R65_CONTROL, R65_EXPERIMENTAL}:
            raise ReadOnlyTransportError("R6.5 connection policy is invalid")
        if attempt_number not in range(R65_MAX_ATTEMPTS_PER_COLLECTION):
            raise ReadOnlyTransportError("collector attempt is outside the frozen retry budget")
        instrument = path.split("/instruments/", 1)[1].split("/", 1)[0]
        with self._lock:
            if len(self._events) >= self.maximum:
                raise RequestBudgetExceeded("R6.5 request ceiling would be exceeded")
            event = BudgetEvent(
                sequence=len(self._events) + 1,
                policy=policy.value,
                path=path,
                instrument=instrument,
                attempt_number=attempt_number,
                retry=attempt_number > 0,
            )
            self._events.append(event)
            return event

    def events(self) -> tuple[BudgetEvent, ...]:
        with self._lock:
            return tuple(self._events)


class ReadOnlyTransportContract(Protocol):
    def get(
        self,
        path: str,
        query: Mapping[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]: ...

    def finish_request(self, *, record_count: int, data_quality: str) -> None: ...

    def drain_request_ledger(self) -> tuple[dict[str, Any], ...]: ...

    def close(self) -> None: ...


class BudgetedABTransport:
    """Validate request equivalence and consume budget immediately before delegation."""

    def __init__(
        self,
        transport: ReadOnlyTransportContract,
        *,
        policy: HttpsConnectionPolicy,
        budget: RequestBudget,
    ) -> None:
        if policy not in {R65_CONTROL, R65_EXPERIMENTAL}:
            raise ValueError("unsupported R6.5 arm policy")
        self.transport = transport
        self.policy = policy
        self.budget = budget
        self._attempt_number = 0

    def begin_collection_attempt(self, *, run_id: str, attempt_number: int) -> None:
        if not run_id or len(run_id) > 200:
            raise ValueError("run_id is invalid")
        if attempt_number not in range(R65_MAX_ATTEMPTS_PER_COLLECTION):
            raise ValueError("attempt number is invalid")
        self._attempt_number = attempt_number
        begin_chain = getattr(self.transport, "begin_request_chain", None)
        if callable(begin_chain):
            begin_chain(run_id)

    def get(
        self,
        path: str,
        query: Mapping[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]:
        if dict(query) != R65_QUERY:
            raise ReadOnlyTransportError("R6.5 request parameters differ from the frozen protocol")
        event = self.budget.authorize(
            policy=self.policy,
            path=path,
            attempt_number=self._attempt_number,
        )
        return self.transport.get(
            path,
            query,
            endpoint_class=endpoint_class,
            retry_count=event.attempt_number,
        )

    def finish_request(self, *, record_count: int, data_quality: str) -> None:
        self.transport.finish_request(record_count=record_count, data_quality=data_quality)

    def drain_request_ledger(self) -> tuple[dict[str, Any], ...]:
        return self.transport.drain_request_ledger()

    def close(self) -> None:
        self.transport.close()


def immutable_deadline(started_at: datetime, protocol: R65Protocol) -> datetime:
    if started_at.tzinfo is None:
        raise ValueError("start timestamp must be timezone-aware")
    return started_at.astimezone(UTC) + timedelta(seconds=protocol.duration_seconds)


def validate_fresh_roots(state_root: Path, evidence_root: Path) -> tuple[str, str]:
    roots = [Path(value).expanduser().resolve() for value in (state_root, evidence_root)]
    if roots[0] == roots[1]:
        raise ValueError("state and evidence roots must be distinct")
    for root in roots:
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise ValueError("R6.5 roots must be absent or empty")
    return root_identity(roots[0]), root_identity(roots[1])


def validate_clock_preflight(*, synchronized: bool, absolute_offset_seconds: float) -> None:
    if not synchronized or not 0 <= absolute_offset_seconds <= 2.0:
        raise RuntimeError("Windows Time synchronization preflight failed")


def validate_credential_material(material: SecretMaterial | None) -> None:
    """Validate injected material after authorization; never retrieves a credential."""
    if material is None:
        raise AuthorizationError("OANDA practice credential is absent")
    if material.source_type is not CredentialSource.WINDOWS_CREDENTIAL_MANAGER:
        raise AuthorizationError("R6.5 requires the approved Windows Credential Manager source")


def _parse_approved_at(value: object, *, now: datetime) -> datetime:
    if not isinstance(value, str):
        raise AuthorizationError("approved timestamp is absent")
    try:
        approved = datetime.fromisoformat(value)
    except ValueError as exc:
        raise AuthorizationError("approved timestamp is invalid") from exc
    if approved.tzinfo is None or approved.astimezone(UTC) > now.astimezone(UTC):
        raise AuthorizationError("approved timestamp must be aware and not in the future")
    return approved.astimezone(UTC)


def validate_owner_authorization(
    receipt: Mapping[str, Any],
    *,
    protocol: R65Protocol,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    now: datetime,
) -> str:
    state_identity, evidence_identity = validate_fresh_roots(state_root, evidence_root)
    expected = {
        "schema": R65_AUTHORIZATION_SCHEMA,
        "decision": R65_AUTHORIZATION_GRANTED,
        "run_id": run_id,
        "candidate_commit_sha": protocol.candidate_commit,
        "candidate_tree_sha": protocol.candidate_tree,
        "protocol_identity": R65_PROTOCOL_ID,
        "protocol_fingerprint": protocol.fingerprint,
        "state_root_identity": state_identity,
        "private_evidence_root_identity": evidence_identity,
        "oanda_practice_credential_source": R65_CREDENTIAL_SOURCE,
        "instruments": list(R65_SYMBOLS),
        "timeframe": R65_TIMEFRAME,
        "transport_a": R65_CONTROL.value,
        "transport_b": R65_EXPERIMENTAL.value,
        "maximum_duration_seconds": R65_DURATION_SECONDS,
        "maximum_total_get_attempts": R65_MAX_GET_ATTEMPTS,
        "maximum_retries": R65_MAX_ATTEMPTS_PER_COLLECTION - 1,
        "connection_policy": "BALANCED_SEQUENTIAL_CROSSOVER",
        "stop_conditions": "RAGNATELA_R6_5_STOP_CONDITIONS_V1",
        "recovery_policy": "NO_HIDDEN_RETRY_PRESERVE_FAILURE_HISTORY",
        "expenditure_ceiling_usd": "0",
        "trading_execution_authority": R65_TRADING_AUTHORITY,
    }
    mismatches = [key for key, value in expected.items() if receipt.get(key) != value]
    _parse_approved_at(receipt.get("approved_timestamp"), now=now)
    if mismatches:
        raise AuthorizationError("R6.5 owner authorization mismatch: " + ",".join(mismatches))
    return sha256(canonical_json_bytes(dict(receipt))).hexdigest()


@dataclass(frozen=True, slots=True)
class AttemptEvidence:
    policy: str
    block: int
    request_chain_id: str
    instrument: str
    attempt_number: int
    started_at: datetime
    duration_ms: float
    status_code: int | None
    outcome: str
    failure_classification: str | None
    connection_generation: int | None
    connection_reused: bool
    connection_recreated: bool
    stale_socket: bool = False


def _percentile(values: Sequence[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(probability * len(ordered)) - 1))
    return round(ordered[index], 6)


def _wilson(successes: int, total: int) -> tuple[float, float] | None:
    if total == 0:
        return None
    z = 1.959963984540054
    proportion = successes / total
    denominator = 1 + z * z / total
    centre = (proportion + z * z / (2 * total)) / denominator
    margin = z * math.sqrt((proportion * (1 - proportion) + z * z / (4 * total)) / total)
    return round(max(0.0, centre - margin), 9), round(min(1.0, centre + margin), 9)


def summarize_attempts(records: Sequence[AttemptEvidence]) -> dict[str, Any]:
    result: dict[str, Any] = {"protocol": R65_PROTOCOL_ID, "arms": {}}
    total_504 = 0
    for policy in (R65_CONTROL.value, R65_EXPERIMENTAL.value):
        rows = [row for row in records if row.policy == policy]
        successes = sum(row.outcome == "SUCCESS" for row in rows)
        gateway_504 = sum(row.status_code == 504 for row in rows)
        total_504 += gateway_504
        generations = {row.connection_generation for row in rows if row.connection_generation is not None}
        latencies = [row.duration_ms for row in rows]
        result["arms"][policy] = {
            "http_attempts": len(rows),
            "successful_gets": successes,
            "failed_gets": len(rows) - successes,
            "http_504_responses": gateway_504,
            "http_504_rate": round(gateway_504 / len(rows), 9) if rows else None,
            "http_504_wilson_95": _wilson(gateway_504, len(rows)),
            "connections_observed": len(generations),
            "connections_per_successful_get": (round(len(generations) / successes, 9) if successes else None),
            "connection_reuse_count": sum(row.connection_reused for row in rows),
            "connection_recreation_count": sum(row.connection_recreated for row in rows),
            "stale_socket_failures": sum(row.stale_socket for row in rows),
            "retry_attempts": sum(row.attempt_number > 0 for row in rows),
            "latency_ms": {
                "p50": round(statistics.median(latencies), 6) if latencies else None,
                "p95": _percentile(latencies, 0.95),
                "p99": _percentile(latencies, 0.99),
            },
        }
    result["gateway_reliability_conclusion"] = (
        "NOT_ESTABLISHED_NO_HTTP_504_EVENTS"
        if total_504 == 0
        else "INSUFFICIENT_FOR_CAUSAL_CLAIM_CLUSTERED_PROVIDER_EVENTS"
    )
    result["independence_warning"] = (
        "Requests within one provider incident are clustered and must not be treated as independent."
    )
    return result


def reconcile_checkpoint(
    *,
    protocol: R65Protocol,
    completed_blocks: Sequence[int],
    used_get_attempts: int,
    stored_deadline: datetime,
    expected_deadline: datetime,
) -> int:
    if stored_deadline != expected_deadline:
        raise ValueError("checkpoint deadline differs from the immutable deadline")
    if used_get_attempts not in range(protocol.maximum_total_get_attempts + 1):
        raise ValueError("checkpoint request count exceeds the approved ceiling")
    unique = tuple(dict.fromkeys(completed_blocks))
    if tuple(completed_blocks) != unique or any(
        block not in range(1, protocol.block_count + 1) for block in unique
    ):
        raise ValueError("checkpoint block history is invalid")
    if unique != tuple(range(1, len(unique) + 1)):
        raise ValueError("checkpoint block sequence is not contiguous")
    return len(unique) + 1


def execute_offline_schedule(
    protocol: R65Protocol,
    execute_arm: Callable[[ScheduledArm], None],
    *,
    started_at: datetime,
    clock: Callable[[], datetime],
) -> int:
    """Exercise scheduling with an injected offline arm; never creates a transport."""
    deadline = immutable_deadline(started_at, protocol)
    executed = 0
    for arm in protocol.schedule():
        if clock().astimezone(UTC) >= deadline:
            break
        execute_arm(arm)
        executed += 1
    return executed


def authorization_draft(
    *,
    protocol: R65Protocol,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
) -> dict[str, Any]:
    return {
        "schema": R65_AUTHORIZATION_SCHEMA,
        "decision": R65_AUTHORIZATION_PENDING,
        "approved_timestamp": None,
        "run_id": run_id,
        "candidate_commit_sha": protocol.candidate_commit,
        "candidate_tree_sha": protocol.candidate_tree,
        "protocol_identity": R65_PROTOCOL_ID,
        "protocol_fingerprint": protocol.fingerprint,
        "state_root_identity": root_identity(state_root),
        "private_evidence_root_identity": root_identity(evidence_root),
        "oanda_practice_credential_source": R65_CREDENTIAL_SOURCE,
        "instruments": list(R65_SYMBOLS),
        "timeframe": R65_TIMEFRAME,
        "transport_a": R65_CONTROL.value,
        "transport_b": R65_EXPERIMENTAL.value,
        "maximum_duration_seconds": R65_DURATION_SECONDS,
        "maximum_total_get_attempts": R65_MAX_GET_ATTEMPTS,
        "maximum_retries": R65_MAX_ATTEMPTS_PER_COLLECTION - 1,
        "connection_policy": "BALANCED_SEQUENTIAL_CROSSOVER",
        "stop_conditions": "RAGNATELA_R6_5_STOP_CONDITIONS_V1",
        "recovery_policy": "NO_HIDDEN_RETRY_PRESERVE_FAILURE_HISTORY",
        "expenditure_ceiling_usd": "0",
        "trading_execution_authority": R65_TRADING_AUTHORITY,
    }


__all__ = [
    "AttemptEvidence",
    "AuthorizationError",
    "BudgetedABTransport",
    "R65Protocol",
    "RequestBudget",
    "RequestBudgetExceeded",
    "ScheduledArm",
    "authorization_draft",
    "execute_offline_schedule",
    "immutable_deadline",
    "reconcile_checkpoint",
    "root_identity",
    "summarize_attempts",
    "validate_clock_preflight",
    "validate_credential_material",
    "validate_fresh_roots",
    "validate_owner_authorization",
]
