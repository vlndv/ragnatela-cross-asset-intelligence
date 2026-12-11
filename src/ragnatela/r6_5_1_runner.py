"""Receipt-gated runner for the amended R6.5.2 OANDA transport comparison.

The module is inert on import.  Credential retrieval and provider construction
occur only after every immutable preflight gate has succeeded.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, ClassVar, Protocol
from uuid import uuid4

from ragnatela.canonical import canonical_json_bytes
from ragnatela.credential_config import (
    DEFAULT_WINDOWS_TARGET,
    CredentialSource,
    SecretMaterial,
    load_oanda_credential,
)
from ragnatela.live_providers import (
    HttpsConnectionPolicy,
    OandaPracticeCandlesProvider,
    ReadOnlyTransportError,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_service import CollectorService, resource_metrics
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import CollectorOwnership, OwnershipLostError, OwnershipSupervisor
from ragnatela.process_conflicts import probe_conflicts
from ragnatela.process_conflicts_v4 import WINDOWS_LAUNCH_POLICY_V4, probe_conflicts_v4
from ragnatela.process_conflicts_v5 import (
    R655_COMMAND,
    R655_V7_COMMAND,
    WINDOWS_HOST_POLICY_V5,
    audit_conflicts_v5,
)
from ragnatela.r6_5_deadline import (
    DEADLINE_POLICY,
    V7_DEADLINE_POLICY,
    V7_JOURNAL_SCHEMA,
    DeadlineJournalError,
    DeadlineReached,
    HardDeadlineBudget,
    HardDeadlineTransport,
    OwnerStop,
    TransmissionDeadline,
)
from ragnatela.r6_5_live_ab import (
    R65_ALLOWED_PATHS,
    R65_BLOCK_COUNT,
    R65_BLOCK_SECONDS,
    R65_CANDLE_COUNT,
    R65_CIRCUIT_FAILURE_THRESHOLD,
    R65_CIRCUIT_RESET_SECONDS,
    R65_CONTROL,
    R65_CREDENTIAL_SOURCE,
    R65_DURATION_SECONDS,
    R65_EXPERIMENTAL,
    R65_MAX_ATTEMPTS_PER_COLLECTION,
    R65_MAX_GET_ATTEMPTS,
    R65_PROVIDER_ID,
    R65_QUERY,
    R65_RETRY_DELAYS_SECONDS,
    R65_SCHEDULED_GETS,
    R65_SYMBOLS,
    R65_TIMEFRAME,
    R65_TRADING_AUTHORITY,
    AuthorizationError,
    BudgetedABTransport,
    BudgetEvent,
    RequestBudget,
    ScheduledArm,
    root_identity,
    validate_clock_preflight,
    validate_credential_material,
)

R652_PROTOCOL_ID = "RAGNATELA_R6_5_2_LIVE_TRANSPORT_AB_V3"
R652_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_2_OWNER_AUTHORIZATION_V2"
R651_PROTOCOL_ID = R652_PROTOCOL_ID  # compatibility import; no V2 receipt is accepted
R651_AUTHORIZATION_SCHEMA = R652_AUTHORIZATION_SCHEMA
R651_AUTHORIZATION_PENDING = "PENDING_OWNER_DECISION"
R651_AUTHORIZATION_GRANTED = "AUTHORIZED"
R651_STOP_CONDITIONS = "RAGNATELA_R6_5_2_STOP_CONDITIONS_V3"
R651_RECOVERY_POLICY = "SAME_RUN_RESUME_NO_REPLAY_NO_DEADLINE_EXTENSION"
R651_SERVICE_ID = "RAGNATELA_R6_5_2_LIVE_AB"
R651_CHECKPOINT_SCHEMA = "RAGNATELA_R6_5_2_CHECKPOINT_V2"
R651_RESULT_SCHEMA = "RAGNATELA_R6_5_2_RESULT_V2"
R653_PROTOCOL_ID = "RAGNATELA_R6_5_3_LIVE_TRANSPORT_AB_V4"
R653_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_3_OWNER_AUTHORIZATION_V3"
R654_PROTOCOL_ID = "RAGNATELA_R6_5_4_LIVE_TRANSPORT_AB_V5"
R654_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_4_OWNER_AUTHORIZATION_V4"
R655_PROTOCOL_ID = "RAGNATELA_R6_5_5_LIVE_TRANSPORT_AB_V6"
R655_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_5_OWNER_AUTHORIZATION_V5"
R655_V7_PROTOCOL_ID = "RAGNATELA_R6_5_5_LIVE_TRANSPORT_AB_V7"
R655_V7_AUTHORIZATION_SCHEMA = "RAGNATELA_R6_5_5_OWNER_AUTHORIZATION_V6"
R651_CONFLICT_POLICY = "EXACT_COMMAND_STATE_ROOT_AND_SQLITE_OWNERSHIP_V3"
_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON object required: {path.name}")
    return value


def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    payload = canonical_json_bytes(dict(value)) + b"\n"
    with temporary.open("wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


@dataclass(frozen=True, slots=True)
class R651Protocol:
    candidate_commit: str
    candidate_tree: str
    identity: ClassVar[str] = R651_PROTOCOL_ID
    authorization_schema: ClassVar[str] = R651_AUTHORIZATION_SCHEMA
    conflict_policy: ClassVar[str] = R651_CONFLICT_POLICY
    stop_conditions: ClassVar[str] = R651_STOP_CONDITIONS
    service_id: ClassVar[str] = R651_SERVICE_ID
    checkpoint_schema: ClassVar[str] = R651_CHECKPOINT_SCHEMA
    result_schema: ClassVar[str] = R651_RESULT_SCHEMA
    manifest_schema: ClassVar[str] = "RAGNATELA_R6_5_2_EVIDENCE_MANIFEST_V2"
    classification_prefix: ClassVar[str] = "R6_5_2"

    def __post_init__(self) -> None:
        if not _SHA_PATTERN.fullmatch(self.candidate_commit) or not _SHA_PATTERN.fullmatch(
            self.candidate_tree
        ):
            raise ValueError("candidate commit and tree must be lowercase 40-character Git SHAs")

    def schedule(self) -> tuple[ScheduledArm, ...]:
        rows: list[ScheduledArm] = []
        for block in range(1, R65_BLOCK_COUNT + 1):
            policies = (R65_CONTROL, R65_EXPERIMENTAL)
            if block % 2 == 0:
                policies = tuple(reversed(policies))
            for position, policy in enumerate(policies, start=1):
                rows.append(ScheduledArm(block, (block - 1) * R65_BLOCK_SECONDS, position, policy))
        return tuple(rows)

    def payload(self) -> dict[str, Any]:
        return {
            "protocol": self.identity,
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
            "duration_seconds": R65_DURATION_SECONDS,
            "block_seconds": R65_BLOCK_SECONDS,
            "block_count": R65_BLOCK_COUNT,
            "scheduled_gets_without_retries": R65_SCHEDULED_GETS,
            "maximum_total_get_attempts": R65_MAX_GET_ATTEMPTS,
            "maximum_attempts_per_collection": R65_MAX_ATTEMPTS_PER_COLLECTION,
            "retry_delays_seconds": list(R65_RETRY_DELAYS_SECONDS),
            "circuit_failure_threshold": R65_CIRCUIT_FAILURE_THRESHOLD,
            "circuit_reset_seconds": R65_CIRCUIT_RESET_SECONDS,
            "timeout_semantics": "PER_SOCKET_OPERATION_NOT_TOTAL_WALL_CLOCK",
            "credential_gate": "AFTER_COMPLETE_PREFLIGHT_ONLY",
            "conflict_probe_policy": self.conflict_policy,
            "recovery_policy": R651_RECOVERY_POLICY,
            "expenditure_ceiling_usd": "0",
            "trading_execution_authority": R65_TRADING_AUTHORITY,
        }

    @property
    def fingerprint(self) -> str:
        return sha256(canonical_json_bytes(self.payload())).hexdigest()


R652Protocol = R651Protocol


class R653Protocol(R651Protocol):
    __slots__ = ()
    identity = R653_PROTOCOL_ID
    authorization_schema = R653_AUTHORIZATION_SCHEMA
    conflict_policy = WINDOWS_LAUNCH_POLICY_V4
    stop_conditions = "RAGNATELA_R6_5_3_STOP_CONDITIONS_V4"
    service_id = "RAGNATELA_R6_5_3_LIVE_AB"
    checkpoint_schema = "RAGNATELA_R6_5_3_CHECKPOINT_V3"
    result_schema = "RAGNATELA_R6_5_3_RESULT_V3"
    manifest_schema = "RAGNATELA_R6_5_3_EVIDENCE_MANIFEST_V3"
    classification_prefix = "R6_5_3"


class R654Protocol(R651Protocol):
    __slots__ = ()
    identity = R654_PROTOCOL_ID
    authorization_schema = R654_AUTHORIZATION_SCHEMA
    conflict_policy = WINDOWS_HOST_POLICY_V5
    stop_conditions = "RAGNATELA_R6_5_4_STOP_CONDITIONS_V5"
    service_id = "RAGNATELA_R6_5_4_LIVE_AB"
    checkpoint_schema = "RAGNATELA_R6_5_4_CHECKPOINT_V4"
    result_schema = "RAGNATELA_R6_5_4_RESULT_V4"
    manifest_schema = "RAGNATELA_R6_5_4_EVIDENCE_MANIFEST_V4"
    classification_prefix = "R6_5_4"


class R655Protocol(R651Protocol):
    __slots__ = ()
    identity = R655_PROTOCOL_ID
    authorization_schema = R655_AUTHORIZATION_SCHEMA
    conflict_policy = WINDOWS_HOST_POLICY_V5
    stop_conditions = "RAGNATELA_R6_5_5_STOP_CONDITIONS_V6"
    service_id = "RAGNATELA_R6_5_5_LIVE_AB"
    checkpoint_schema = "RAGNATELA_R6_5_5_CHECKPOINT_V5"
    result_schema = "RAGNATELA_R6_5_5_RESULT_V5"
    manifest_schema = "RAGNATELA_R6_5_5_EVIDENCE_MANIFEST_V5"
    classification_prefix = "R6_5_5"

    def payload(self) -> dict[str, Any]:
        return {**super().payload(), "deadline_transmission_policy": DEADLINE_POLICY}


class R655V7Protocol(R655Protocol):
    __slots__ = ()
    identity = R655_V7_PROTOCOL_ID
    authorization_schema = R655_V7_AUTHORIZATION_SCHEMA
    stop_conditions = "RAGNATELA_R6_5_5_STOP_CONDITIONS_V7"
    service_id = "RAGNATELA_R6_5_5_V7_LIVE_AB"
    checkpoint_schema = "RAGNATELA_R6_5_5_CHECKPOINT_V6"
    result_schema = "RAGNATELA_R6_5_5_RESULT_V6"
    manifest_schema = "RAGNATELA_R6_5_5_EVIDENCE_MANIFEST_V6"
    classification_prefix = "R6_5_5_V7"

    def lifecycle_contract(self) -> dict[str, Any]:
        return {
            "deadline_transmission_policy": V7_DEADLINE_POLICY,
            "transmission_journal_schema": V7_JOURNAL_SCHEMA,
            "shutdown_policy": "QUIESCE_CLOSE_FENCED_FINAL_EVIDENCE_STOPPED_THEN_RELEASE",
            "recovery_policy": "SAME_BOOT_SAME_RUN_ANCHORED_JOURNAL_NO_UNCERTAINTY_OR_REPLAY",
            "response_policy": "CUT_OFF_MORE_SOCKET_READS_WITHOUT_REVERSING_A_CONFIRMED_WRITE",
            "stop_conditions": self.stop_conditions,
        }

    def payload(self) -> dict[str, Any]:
        return {**super().payload(), **self.lifecycle_contract()}


def authorization_draft(
    *, protocol: R651Protocol, run_id: str, state_root: Path, evidence_root: Path
) -> dict[str, Any]:
    result = {
        "schema": protocol.authorization_schema,
        "decision": R651_AUTHORIZATION_PENDING,
        "approved_timestamp": None,
        "run_id": run_id,
        "candidate_commit_sha": protocol.candidate_commit,
        "candidate_tree_sha": protocol.candidate_tree,
        "protocol_identity": protocol.identity,
        "protocol_fingerprint": protocol.fingerprint,
        "state_root_identity": root_identity(state_root),
        "private_evidence_root_identity": root_identity(evidence_root),
        "oanda_practice_credential_source": R65_CREDENTIAL_SOURCE,
        "instruments": list(R65_SYMBOLS),
        "routes": list(R65_ALLOWED_PATHS),
        "request_parameters": dict(R65_QUERY),
        "timeframe": R65_TIMEFRAME,
        "transport_a": R65_CONTROL.value,
        "transport_b": R65_EXPERIMENTAL.value,
        "maximum_duration_seconds": R65_DURATION_SECONDS,
        "maximum_total_get_attempts": R65_MAX_GET_ATTEMPTS,
        "maximum_retries": R65_MAX_ATTEMPTS_PER_COLLECTION - 1,
        "connection_policy": "BALANCED_SEQUENTIAL_CROSSOVER",
        "conflict_probe_policy": protocol.conflict_policy,
        "stop_conditions": protocol.stop_conditions,
        "recovery_policy": R651_RECOVERY_POLICY,
        "expenditure_ceiling_usd": "0",
        "trading_execution_authority": R65_TRADING_AUTHORITY,
    }
    if isinstance(protocol, R655V7Protocol):
        result.update(
            protocol.lifecycle_contract(),
            retry_delays_seconds=list(R65_RETRY_DELAYS_SECONDS),
            circuit_failure_threshold=R65_CIRCUIT_FAILURE_THRESHOLD,
            circuit_reset_seconds=R65_CIRCUIT_RESET_SECONDS,
        )
    elif isinstance(protocol, R655Protocol):
        result["deadline_transmission_policy"] = DEADLINE_POLICY
    return result


def _approval_timestamp(value: object, now: datetime) -> datetime:
    if not isinstance(value, str):
        raise AuthorizationError("approved timestamp is absent")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise AuthorizationError("approved timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AuthorizationError("approved timestamp must be offset-aware")
    parsed = parsed.astimezone(UTC)
    if parsed > now.astimezone(UTC):
        raise AuthorizationError("approved timestamp is in the future")
    return parsed


def validate_authorization(
    receipt: Mapping[str, Any],
    *,
    protocol: R651Protocol,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    now: datetime,
) -> str:
    expected = authorization_draft(
        protocol=protocol, run_id=run_id, state_root=state_root, evidence_root=evidence_root
    )
    expected["decision"] = R651_AUTHORIZATION_GRANTED
    expected.pop("approved_timestamp")
    mismatches = [key for key, value in expected.items() if receipt.get(key) != value]
    _approval_timestamp(receipt.get("approved_timestamp"), now)
    if mismatches:
        raise AuthorizationError("R6.5.2 owner authorization mismatch: " + ",".join(mismatches))
    if set(receipt) != set(expected) | {"approved_timestamp"}:
        raise AuthorizationError("R6.5.2 owner authorization contains unknown or missing fields")
    return sha256(canonical_json_bytes(dict(receipt))).hexdigest()


@dataclass(frozen=True, slots=True)
class ClockEvidence:
    synchronized: bool
    absolute_offset_seconds: float
    source: str
    leap_indicator: int | None = None
    stratum: int | None = None


def windows_clock_probe() -> ClockEvidence:
    if os.name != "nt":
        raise RuntimeError("R6.5.2 live execution requires Windows Time")
    w32tm = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "w32tm.exe"
    status = subprocess.run(
        [str(w32tm), "/query", "/status", "/verbose"],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    ).stdout
    source_match = re.search(r"(?im)^Source:\s*(.+?)\s*$", status)
    leap_match = re.search(r"(?im)^Leap Indicator:\s*(\d+)", status)
    stratum_match = re.search(r"(?im)^Stratum:\s*(\d+)", status)
    offset_match = re.search(r"(?im)^Phase Offset:\s*([+-]?[0-9.]+)s", status)
    source = source_match.group(1).strip() if source_match else "UNKNOWN"
    synchronized = bool(source_match) and source.casefold() not in {
        "local cmos clock",
        "free-running system clock",
        "unknown",
    }
    if leap_match and int(leap_match.group(1)) == 3:
        synchronized = False
    if offset_match is None:
        raise RuntimeError("Windows Time phase offset is unavailable")
    return ClockEvidence(
        synchronized=synchronized,
        absolute_offset_seconds=abs(float(offset_match.group(1))),
        source=source[:200],
        leap_indicator=int(leap_match.group(1)) if leap_match else None,
        stratum=int(stratum_match.group(1)) if stratum_match else None,
    )


def verify_git_candidate(repository_root: Path, protocol: R651Protocol) -> None:
    root = repository_root.resolve()
    git = shutil.which("git")
    if git is None or not Path(git).is_absolute():
        raise RuntimeError("Git executable is unavailable")
    head = subprocess.run(
        [git, "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True, timeout=15
    ).stdout.strip()
    tree = subprocess.run(
        [git, "rev-parse", "HEAD^{tree}"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    ).stdout.strip()
    if (head, tree) != (protocol.candidate_commit, protocol.candidate_tree):
        raise AuthorizationError("executable candidate commit or tree mismatch")
    status = subprocess.run(
        [git, "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    ).stdout.splitlines()
    executable_changes = []
    for line in status:
        relative = line[3:].replace("\\", "/")
        if relative.startswith(("src/", "tools/")) or relative in {"pyproject.toml"}:
            executable_changes.append(relative)
    if executable_changes:
        raise AuthorizationError("executable worktree differs from the authorized candidate")


def default_conflict_probe(run_id: str, state_root: Path) -> tuple[str, ...]:
    """Return only evidence-backed or fail-closed blockers for the exact state root."""
    return probe_conflicts(run_id, state_root)


def _check_process_conflicts(
    protocol: R651Protocol,
    run_id: str,
    state_root: Path,
    probe: Callable[[str, Path], Sequence[str]] | None,
) -> dict[str, object] | None:
    is_v4 = protocol.conflict_policy == WINDOWS_LAUNCH_POLICY_V4
    is_v5 = protocol.conflict_policy == WINDOWS_HOST_POLICY_V5
    discovery = None
    if is_v5:
        if probe is not None:
            raise AuthorizationError("V5 requires the versioned process and ownership probe")
        if isinstance(protocol, R655Protocol):
            command = R655_V7_COMMAND if isinstance(protocol, R655V7Protocol) else R655_COMMAND
            conflicts, discovery = audit_conflicts_v5(run_id, state_root, expected_command=command)
        else:
            conflicts, discovery = audit_conflicts_v5(run_id, state_root)
    else:
        selected = probe if probe is not None else (probe_conflicts_v4 if is_v4 else default_conflict_probe)
        conflicts = tuple(selected(run_id, state_root))
    if conflicts:
        prefix = "conflicting RAGNATELA collector detected"
        detail = f"{prefix}: {', '.join(conflicts[:10])}" if is_v4 or is_v5 else prefix
        if discovery:
            detail += f"; discovery={discovery['attempts']}"
        raise AuthorizationError(detail)
    return discovery


def _fresh_roots(state_root: Path, evidence_root: Path) -> None:
    state = state_root.resolve()
    evidence = evidence_root.resolve()
    if state == evidence:
        raise AuthorizationError("state and evidence roots must be distinct")
    for root in (state, evidence):
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise AuthorizationError("state and private evidence roots must be absent or empty")


@dataclass(frozen=True, slots=True)
class PreflightEvidence:
    receipt_sha256: str
    candidate_commit: str
    candidate_tree: str
    protocol_fingerprint: str
    clock: ClockEvidence
    checked_at: str


@dataclass(frozen=True, slots=True)
class PreflightEvidenceV5(PreflightEvidence):
    process_discovery: dict[str, object]


def _preflight_evidence(
    protocol: R651Protocol,
    receipt_digest: str,
    clock: ClockEvidence,
    now: datetime,
    discovery: dict[str, object] | None,
) -> PreflightEvidence:
    args = (
        receipt_digest,
        protocol.candidate_commit,
        protocol.candidate_tree,
        protocol.fingerprint,
        clock,
        _iso(now),
    )
    return PreflightEvidenceV5(*args, discovery) if discovery is not None else PreflightEvidence(*args)


def preflight(
    *,
    receipt: Mapping[str, Any],
    protocol: R651Protocol,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    repository_root: Path,
    now: datetime,
    clock_probe: Callable[[], ClockEvidence] = windows_clock_probe,
    conflict_probe: Callable[[str, Path], Sequence[str]] | None = None,
    candidate_verifier: Callable[[Path, R651Protocol], None] = verify_git_candidate,
) -> PreflightEvidence:
    _fresh_roots(state_root, evidence_root)
    receipt_digest = validate_authorization(
        receipt,
        protocol=protocol,
        run_id=run_id,
        state_root=state_root,
        evidence_root=evidence_root,
        now=now,
    )
    candidate_verifier(repository_root, protocol)
    clock = clock_probe()
    validate_clock_preflight(
        synchronized=clock.synchronized, absolute_offset_seconds=clock.absolute_offset_seconds
    )
    discovery = _check_process_conflicts(protocol, run_id, state_root, conflict_probe)
    if state_root.joinpath("collector.lease.json").exists():
        raise AuthorizationError("unauthorized collector lease exists")
    if R65_SCHEDULED_GETS != 120 or R65_MAX_GET_ATTEMPTS != 480:
        raise RuntimeError("frozen request budget constants changed")
    return _preflight_evidence(protocol, receipt_digest, clock, now, discovery)


def resume_preflight(
    *,
    receipt: Mapping[str, Any],
    protocol: R651Protocol,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    repository_root: Path,
    now: datetime,
    clock_probe: Callable[[], ClockEvidence] = windows_clock_probe,
    conflict_probe: Callable[[str, Path], Sequence[str]] | None = None,
    candidate_verifier: Callable[[Path, R651Protocol], None] = verify_git_candidate,
) -> tuple[PreflightEvidence, dict[str, Any]]:
    if not state_root.is_dir() or not evidence_root.is_dir():
        raise AuthorizationError("same-run recovery roots do not exist")
    receipt_digest = validate_authorization(
        receipt,
        protocol=protocol,
        run_id=run_id,
        state_root=state_root,
        evidence_root=evidence_root,
        now=now,
    )
    checkpoint = _read_json(evidence_root / "checkpoint.json")
    if checkpoint.get("schema") != protocol.checkpoint_schema or checkpoint.get("run_id") != run_id:
        raise AuthorizationError("same-run recovery checkpoint mismatch")
    if checkpoint.get("receipt_sha256") != receipt_digest:
        raise AuthorizationError("same-run recovery receipt digest mismatch")
    private_receipt = _read_json(evidence_root / "authorization-receipt.json")
    if sha256(canonical_json_bytes(private_receipt)).hexdigest() != receipt_digest:
        raise AuthorizationError("private authorization evidence mismatch")
    if checkpoint.get("state") == "STOPPED" or (
        isinstance(protocol, R655V7Protocol) and checkpoint.get("state") == "FINALIZING_NO_RESUME"
    ):
        raise AuthorizationError("stopped or finalizing run cannot be resumed")
    if isinstance(protocol, R655V7Protocol) and checkpoint.get("state") not in {
        "PREFLIGHT_PASSED_BEFORE_CREDENTIAL",
        "RUNNING",
    }:
        raise AuthorizationError("V7 recovery checkpoint state is not recognized")
    candidate_verifier(repository_root, protocol)
    clock = clock_probe()
    validate_clock_preflight(
        synchronized=clock.synchronized, absolute_offset_seconds=clock.absolute_offset_seconds
    )
    discovery = _check_process_conflicts(protocol, run_id, state_root, conflict_probe)
    if (
        state_root.joinpath("collector.lease.json").exists()
        and not state_root.joinpath("ragnatela.sqlite3").exists()
    ):
        raise AuthorizationError("lease exists without authoritative SQLite ownership state")
    return (
        _preflight_evidence(protocol, receipt_digest, clock, now, discovery),
        checkpoint,
    )


class DurableRequestBudget(RequestBudget):
    """Fail-before-send budget whose admission decisions survive a process crash."""

    def __init__(
        self,
        maximum: int,
        ledger_path: Path,
        *,
        admission_guard: Callable[[], bool] = lambda: True,
        restore: bool = False,
    ) -> None:
        super().__init__(maximum)
        self.ledger_path = ledger_path
        self.admission_guard = admission_guard
        self._durable_lock = threading.Lock()
        if restore and ledger_path.exists():
            restored: list[BudgetEvent] = []
            for raw in ledger_path.read_text(encoding="utf-8").splitlines():
                item = json.loads(raw)
                event = BudgetEvent(**item)
                if event.sequence != len(restored) + 1:
                    raise AuthorizationError("durable GET ledger sequence is invalid")
                restored.append(event)
            if len(restored) > maximum:
                raise AuthorizationError("durable GET ledger exceeds the authorization ceiling")
            with self._lock:
                self._events.extend(restored)

    def authorize(self, *, policy: HttpsConnectionPolicy, path: str, attempt_number: int) -> BudgetEvent:
        with self._durable_lock:
            if not self.admission_guard():
                raise ReadOnlyTransportError("immutable deadline forbids another GET")
            event = super().authorize(policy=policy, path=path, attempt_number=attempt_number)
            try:
                payload = canonical_json_bytes(asdict(event)) + b"\n"
                with self.ledger_path.open("ab") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
            except Exception:
                with self._lock:
                    self._events.pop()
                raise
            return event


class ProviderFactory(Protocol):
    def __call__(
        self,
        material: SecretMaterial,
        policy: HttpsConnectionPolicy,
        budget: RequestBudget,
        clock: Callable[[], datetime],
    ) -> OandaPracticeCandlesProvider: ...


def default_provider_factory(
    material: SecretMaterial,
    policy: HttpsConnectionPolicy,
    budget: RequestBudget,
    clock: Callable[[], datetime],
) -> OandaPracticeCandlesProvider:
    provider = OandaPracticeCandlesProvider(
        material.value, count=R65_CANDLE_COUNT, connection_policy=policy, clock=clock
    )
    # The crossover schedule, not the general collector cadence, owns admission.
    # Both arms must execute within one matched block without being suppressed by
    # the ordinary 60-second provider interval.
    provider.minimum_interval_seconds = 0.0
    provider.transport = BudgetedABTransport(provider.transport, policy=policy, budget=budget)
    return provider


def _v6_provider(
    material: SecretMaterial,
    policy: HttpsConnectionPolicy,
    budget: HardDeadlineBudget,
    clock: Callable[[], datetime],
) -> OandaPracticeCandlesProvider:
    provider = OandaPracticeCandlesProvider(
        material.value, count=R65_CANDLE_COUNT, connection_policy=policy, clock=clock
    )
    provider.minimum_interval_seconds = 0.0
    transport = HardDeadlineTransport(provider.transport, policy=policy, budget=budget)
    provider.transport.connection_factory = transport.connection
    provider.transport = transport
    return provider


def _windows_boot_marker() -> str | None:
    """Corroborate continuity for recovery, never reconstruct an elapsed budget from UTC."""
    if os.name != "nt":
        return None
    path = (
        Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    if not path.is_absolute():
        return None
    command = (
        "$e = Get-WinEvent -FilterHashtable "
        "@{LogName='System';ProviderName='Microsoft-Windows-Kernel-General';Id=12} -MaxEvents 1 -ErrorAction Stop; "
        "'{0}:{1}' -f $e.RecordId,$e.TimeCreated.ToUniversalTime().Ticks"
    )
    try:
        result = subprocess.run(
            [str(path), "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            check=True,
            timeout=8,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    return result if re.fullmatch(r"\d+:\d+", result) else None


def _v6_clock_window(
    start: datetime,
    utc_deadline: datetime,
    monotonic: Callable[[], float],
    boot_marker: str | None,
    prior: Mapping[str, Any] | None,
) -> tuple[float, TransmissionDeadline]:
    now = monotonic()
    if prior is None:
        if not math.isfinite(now):
            raise AuthorizationError("invalid V6 monotonic clock")
        return now, TransmissionDeadline(now + R65_DURATION_SECONDS, monotonic)
    since, cutoff = prior.get("monotonic_start"), prior.get("monotonic_deadline")
    if (
        boot_marker is None
        or prior.get("windows_boot_marker") != boot_marker
        or type(since) not in (float, int)
        or type(cutoff) not in (float, int)
        or not all(math.isfinite(x) for x in (since, cutoff, now))
        or cutoff != since + R65_DURATION_SECONDS
        or not since <= now < cutoff
        or utc_deadline != start + timedelta(seconds=R65_DURATION_SECONDS)
    ):
        raise AuthorizationError("V6 recovery cannot prove the original unexpired same-boot deadline")
    return since, TransmissionDeadline(cutoff, monotonic)


def load_authorized_oanda_credential() -> SecretMaterial | None:
    """Select only the receipt-approved Windows credential source and target."""
    return load_oanda_credential(
        {
            "RAGNATELA_OANDA_CREDENTIAL_SOURCE": CredentialSource.WINDOWS_CREDENTIAL_MANAGER.value,
            "RAGNATELA_OANDA_CREDENTIAL_TARGET": DEFAULT_WINDOWS_TARGET,
        }
    )


def _latest_run(store: ObservatoryStore) -> dict[str, Any] | None:
    row = store.connection.execute(
        "SELECT * FROM collection_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def _heartbeat(
    store: ObservatoryStore,
    config: ObservatoryConfig,
    *,
    service_id: str,
    started_at: datetime,
    now: datetime,
    state: str,
) -> None:
    store.heartbeat(
        service_id=service_id,
        process_id=os.getpid(),
        started_at=started_at,
        heartbeat_at=now,
        state=state,
        metrics=resource_metrics(config, store=store),
    )


def _wait_until(
    target: float,
    *,
    monotonic: Callable[[], float],
    sleeper: Callable[[float], None],
    stop_requested: Callable[[], bool],
) -> bool:
    while monotonic() < target:
        if stop_requested():
            return False
        sleeper(min(0.25, max(0.0, target - monotonic())))
    return True


def _final_verify(database_path: Path, service_id: str) -> dict[str, Any]:
    with ObservatoryStore.open_read_only(database_path) as store:
        status = store.service_status(service_id)
        integrity = store.integrity_check()
        ownership = status.get("ownership", {})
        return {
            "sqlite_integrity": integrity,
            "service_state": status.get("state"),
            "ownership_state": ownership.get("state"),
            "ownership_generation": ownership.get("generation"),
        }


def _v7_incident(
    root: Path, run_id: str, event: str, error: BaseException, *, budget: HardDeadlineBudget | None
) -> None:
    """Preserve independent evidence without changing SQLite or the run checkpoint."""
    try:
        _write_json_atomic(
            root / f"incident-{uuid4().hex}.json",
            {
                "schema": "RAGNATELA_R6_5_5_INCIDENT_V1",
                "run_id": run_id,
                "event": event,
                "error_class": type(error).__name__,
                "transmission": budget.summary() if budget is not None else None,
            },
        )
    except OSError:
        return  # Keep the original incident visible if the disk cannot accept more.


def run_live_ab(
    *,
    receipt_path: Path,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    repository_root: Path,
    candidate_commit: str,
    candidate_tree: str,
    utc_clock: Callable[[], datetime] = _utc_now,
    monotonic: Callable[[], float] = time.monotonic,
    sleeper: Callable[[float], None] = time.sleep,
    clock_probe: Callable[[], ClockEvidence] = windows_clock_probe,
    conflict_probe: Callable[[str, Path], Sequence[str]] | None = None,
    candidate_verifier: Callable[[Path, R651Protocol], None] = verify_git_candidate,
    credential_loader: Callable[[], SecretMaterial | None] = load_authorized_oanda_credential,
    provider_factory: ProviderFactory = default_provider_factory,
    resume: bool = False,
    protocol_type: type[R651Protocol] = R651Protocol,
) -> dict[str, Any]:
    """Execute one authorized run, or explicitly reconcile that same run after a crash."""

    for root in (state_root, evidence_root, repository_root, receipt_path):
        if not Path(root).is_absolute():
            raise ValueError("all R6.5.2 execution paths must be absolute")
    protocol = protocol_type(candidate_commit, candidate_tree)
    hard_cutoff = isinstance(protocol, R655Protocol)
    v7 = isinstance(protocol, R655V7Protocol)
    if v7 and any(receipt_path.resolve().is_relative_to(p.resolve()) for p in (state_root, evidence_root)):
        raise AuthorizationError("V7 receipt must be outside the bound run roots")
    if hard_cutoff and provider_factory is not default_provider_factory:
        raise AuthorizationError("deadline protocol requires its versioned guarded HTTPS provider")
    receipt = _read_json(receipt_path)
    checkpoint_path = evidence_root / "checkpoint.json"
    stop_event = threading.Event()
    ownership_guard: Callable[[], None] | None = None
    config = ObservatoryConfig(
        state_root=state_root,
        poll_seconds=R65_BLOCK_SECONDS,
        heartbeat_seconds=15.0,
        lease_stale_seconds=120.0,
        reconnect_attempts=R65_MAX_ATTEMPTS_PER_COLLECTION - 1,
        reconnect_base_seconds=R65_RETRY_DELAYS_SECONDS[0],
        circuit_failure_threshold=R65_CIRCUIT_FAILURE_THRESHOLD,
        circuit_reset_seconds=R65_CIRCUIT_RESET_SECONDS,
    )

    def stop_requested() -> bool:
        return stop_event.is_set() or config.stop_path.exists()

    def check_owner() -> None:
        if ownership_guard is not None:
            ownership_guard()

    if resume:
        preflight_evidence, checkpoint = resume_preflight(
            receipt=receipt,
            protocol=protocol,
            run_id=run_id,
            state_root=state_root,
            evidence_root=evidence_root,
            repository_root=repository_root,
            now=utc_clock(),
            clock_probe=clock_probe,
            conflict_probe=conflict_probe,
            candidate_verifier=candidate_verifier,
        )
        started_at = datetime.fromisoformat(str(checkpoint["started_at"])).astimezone(UTC)
        deadline = datetime.fromisoformat(str(checkpoint["immutable_deadline"])).astimezone(UTC)
        completed = [dict(row) for row in checkpoint.get("completed_arms", [])]
        for row in completed:
            if row.get("status") == "IN_PROGRESS":
                row["status"] = "INTERRUPTED_NO_REPLAY"
    else:
        preflight_evidence = preflight(
            receipt=receipt,
            protocol=protocol,
            run_id=run_id,
            state_root=state_root,
            evidence_root=evidence_root,
            repository_root=repository_root,
            now=utc_clock(),
            clock_probe=clock_probe,
            conflict_probe=conflict_probe,
            candidate_verifier=candidate_verifier,
        )
        # Root creation is the first mutation and occurs only after complete preflight.
        if v7:
            evidence_root.mkdir(parents=True, exist_ok=False)
        state_root.mkdir(parents=True, exist_ok=True)
        if not v7:
            evidence_root.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(evidence_root / "preflight.json", asdict(preflight_evidence))
        _write_json_atomic(evidence_root / "authorization-receipt.json", receipt)
        started_at = utc_clock().astimezone(UTC)
        deadline = started_at + timedelta(seconds=R65_DURATION_SECONDS)
        completed: list[dict[str, Any]] = []
    hard_budget = None
    boot_marker = None
    resume_journal_sha256 = None
    if hard_cutoff:
        boot_marker = _windows_boot_marker()
        if not resume:
            started_at = utc_clock().astimezone(UTC)
            deadline = started_at + timedelta(seconds=R65_DURATION_SECONDS)
        started_monotonic, write_deadline = _v6_clock_window(
            started_at, deadline, monotonic, boot_marker, checkpoint if resume else None
        )
        if v7:
            write_deadline = replace(write_deadline, stop_requested=stop_requested, check_owner=check_owner)
        deadline_monotonic = write_deadline.cutoff
        journal_path = evidence_root / "get-budget.jsonl"
        try:
            if resume:
                resume_journal_sha256 = sha256(journal_path.read_bytes()).hexdigest()
            hard_budget = HardDeadlineBudget(
                journal_path,
                write_deadline,
                binding=f"{preflight_evidence.receipt_sha256}:{deadline_monotonic}",
                restore=resume,
                v7=v7,
            )
            if resume and hard_budget.used < int(checkpoint.get("conservatively_charged_gets", 0)):
                raise DeadlineJournalError("durable GET journal lost checkpointed charges")
            if v7 and resume:
                hard_budget.verify_prefix(checkpoint.get("journal_anchor"))
                if hard_budget.summary()["uncertain_or_unresolved_writes"]:
                    error = AuthorizationError("uncertain transmission forbids same-run continuation")
                    _v7_incident(evidence_root, run_id, "RECOVERY_UNCERTAIN", error, budget=hard_budget)
                    raise error
        except (OSError, DeadlineJournalError) as exc:
            if v7 and resume:
                _v7_incident(evidence_root, run_id, "RECOVERY_EVIDENCE_REJECTED", exc, budget=hard_budget)
            raise
        write_deadline.require_open()
    else:
        started_monotonic = monotonic()
        remaining_seconds = max(0.0, (deadline - utc_clock().astimezone(UTC)).total_seconds())
        deadline_monotonic = started_monotonic + remaining_seconds

    def deadline_reached() -> bool:
        reading = monotonic()
        return (
            (v7 and not math.isfinite(reading))
            or reading >= deadline_monotonic
            or (not hard_cutoff and utc_clock() >= deadline)
        )

    def bounded_retry_sleep(seconds: float) -> None:
        if hard_cutoff:
            seconds = min(seconds, max(0.0, deadline_monotonic - monotonic()))
        if v7:
            _wait_until(
                monotonic() + seconds, monotonic=monotonic, sleeper=sleeper, stop_requested=stop_requested
            )
        else:
            sleeper(seconds)

    def save_checkpoint(state: str, transmitted_gets: int) -> None:
        extra = {}
        if hard_budget is not None:
            summary = hard_budget.summary()
            transmitted_gets = summary["confirmed_http_writes"]
            extra = {
                **summary,
                "monotonic_start": started_monotonic,
                "monotonic_deadline": deadline_monotonic,
                "windows_boot_marker": boot_marker,
            }
            if v7:
                extra["journal_anchor"] = hard_budget.anchor()
        _write_json_atomic(
            checkpoint_path,
            {
                "schema": protocol.checkpoint_schema,
                "run_id": run_id,
                "started_at": _iso(started_at),
                "immutable_deadline": _iso(deadline),
                "completed_arms": completed,
                "transmitted_gets": transmitted_gets,
                "receipt_sha256": preflight_evidence.receipt_sha256,
                "state": state,
                **extra,
            },
        )

    if not v7 and not (hard_cutoff and resume):
        save_checkpoint(
            "PREFLIGHT_PASSED_BEFORE_CREDENTIAL", int(checkpoint.get("transmitted_gets", 0)) if resume else 0
        )

    def load_material() -> SecretMaterial:
        material = credential_loader()
        validate_credential_material(material)
        if material is None:
            raise AuthorizationError("OANDA practice credential is absent")
        return material

    legacy_material = None if v7 else load_material()
    config.ensure_directories()
    budget = (
        hard_budget
        if hard_budget is not None
        else DurableRequestBudget(
            R65_MAX_GET_ATTEMPTS,
            evidence_root / "get-budget.jsonl",
            admission_guard=lambda: monotonic() < deadline_monotonic and utc_clock() < deadline,
            restore=resume,
        )
    )
    services: dict[HttpsConnectionPolicy, CollectorService] = {}
    providers: dict[HttpsConnectionPolicy, OandaPracticeCandlesProvider] = {}

    def prepare_services(material: SecretMaterial) -> None:
        for policy in (R65_CONTROL, R65_EXPERIMENTAL):
            provider = (
                _v6_provider(material, policy, hard_budget, utc_clock)
                if hard_budget is not None
                else provider_factory(material, policy, budget, utc_clock)
            )
            providers[policy] = provider
            services[policy] = CollectorService(
                config, (provider,), clock=utc_clock, sleeper=bounded_retry_sleep if hard_cutoff else sleeper
            )

    if legacy_material is not None:
        prepare_services(legacy_material)

    def quiesce_services() -> None:
        if hard_budget is not None:
            hard_budget.seal()
        closing = tuple(services.values())
        services.clear()
        # Attempt both closes even if one fails. The resource-stack fallback is idempotent.
        with ExitStack() as closes:
            for service in closing:
                closes.callback(service.close)

    previous_handlers: dict[int, Any] = {}

    def request_stop(_signum: int, _frame: object) -> None:
        stop_event.set()

    for code in (signal.SIGINT, signal.SIGTERM):
        try:
            previous_handlers[code] = signal.signal(code, request_stop)
        except (ValueError, OSError):
            pass

    stop_reason = "SCHEDULE_COMPLETE"
    ownership = CollectorOwnership(
        config.database_path,
        config.lease_path,
        stale_seconds=config.lease_stale_seconds,
        clock=utc_clock,
    )
    generation = None
    try:
        with ExitStack() as resources:
            if not v7:
                resources.callback(lambda: [service.close() for service in services.values()])
            resources.enter_context(ownership)
            if ownership.fence is None:
                raise RuntimeError("ownership acquisition returned no fence")
            generation = ownership.fence.generation
            if (
                hard_budget is not None
                and resume
                and (
                    _read_json(checkpoint_path) != checkpoint
                    or sha256(hard_budget.path.read_bytes()).hexdigest() != resume_journal_sha256
                )
            ):
                raise AuthorizationError("V6 checkpoint or GET journal changed before ownership acquisition")
            store = resources.enter_context(
                ObservatoryStore.open_collector(config.database_path, ownership.fence, clock=utc_clock)
            )
            supervisor = resources.enter_context(
                OwnershipSupervisor(ownership, interval_seconds=config.heartbeat_seconds)
            )
            if v7:
                ownership_guard = supervisor.assert_healthy
                resources.callback(quiesce_services)
                if resume:
                    _v7_incident(
                        evidence_root,
                        run_id,
                        "PREVIOUS_ATTEMPT_ABRUPT_OR_INCOMPLETE",
                        RuntimeError(),
                        budget=hard_budget,
                    )
                save_checkpoint("PREFLIGHT_PASSED_BEFORE_CREDENTIAL", budget.used)
                hard_budget.deadline.require_open()
                prepare_services(load_material())
            for service in services.values():
                service._ownership_supervisor = supervisor
            _heartbeat(
                store,
                config,
                service_id=protocol.service_id,
                started_at=started_at,
                now=utc_clock(),
                state="STARTING",
            )

            for arm in protocol.schedule():
                arm_key = (arm.block, arm.position)
                if any((row.get("block"), row.get("position")) == arm_key for row in completed):
                    continue
                if deadline_reached():
                    stop_reason = "IMMUTABLE_DEADLINE"
                    break
                if stop_requested():
                    stop_reason = "OWNER_STOP"
                    break
                if arm.position == 1:
                    try:
                        live_clock = clock_probe()
                        validate_clock_preflight(
                            synchronized=live_clock.synchronized,
                            absolute_offset_seconds=live_clock.absolute_offset_seconds,
                        )
                    except Exception:  # noqa: BLE001 - clock safety fails closed without new GETs
                        stop_reason = "CLOCK_SAFETY_FAILURE"
                        break
                if hard_cutoff:
                    target = started_monotonic + arm.offset_seconds
                    seconds_until_target = target - monotonic()
                else:
                    target_utc = started_at + timedelta(seconds=arm.offset_seconds)
                    seconds_until_target = (target_utc - utc_clock().astimezone(UTC)).total_seconds()
                    target = monotonic() + max(0.0, seconds_until_target)
                if seconds_until_target < -R65_BLOCK_SECONDS:
                    completed.append(
                        {
                            "block": arm.block,
                            "position": arm.position,
                            "policy": arm.policy.value,
                            "status": "MISSED_NO_CATCH_UP",
                        }
                    )
                    continue
                if not _wait_until(
                    target,
                    monotonic=monotonic,
                    sleeper=sleeper,
                    stop_requested=stop_requested,
                ):
                    stop_reason = "OWNER_STOP"
                    break
                if hard_cutoff and deadline_reached():
                    stop_reason = "IMMUTABLE_DEADLINE"
                    break
                if v7 and stop_requested():
                    stop_reason = "OWNER_STOP"
                    break
                supervisor.assert_healthy()
                service = services[arm.policy]
                provider = providers[arm.policy]
                arm_started = utc_clock().astimezone(UTC)
                completed.append(
                    {
                        "block": arm.block,
                        "position": arm.position,
                        "policy": arm.policy.value,
                        "started_at": _iso(arm_started),
                        "status": "IN_PROGRESS",
                    }
                )
                save_checkpoint("RUNNING", budget.used)
                try:
                    if v7:
                        result = service.collect_provider(
                            store,
                            provider,
                            as_of=arm_started,
                            authorize_admission=hard_budget.deadline.require_open,
                        )
                    else:
                        result = service.collect_provider(store, provider, as_of=arm_started)
                except (DeadlineReached, OwnerStop) as exc:
                    # The write-ahead arm intent is not a collection admission.
                    stop_reason = "OWNER_STOP" if isinstance(exc, OwnerStop) else "IMMUTABLE_DEADLINE"
                    completed[-1].update(status="NOT_ADMITTED", non_retryable_failure=type(exc).__name__)
                    break
                run = _latest_run(store)
                completed[-1].update(
                    {
                        "finished_at": _iso(utc_clock()),
                        "status": result["status"],
                        "collection_run_id": run.get("run_id") if run else None,
                        "inserted": result["inserted"],
                        "duplicates": result["duplicates"],
                        "failures": result["failures"],
                    }
                )
                supervisor.renew_if_due()
                _heartbeat(
                    store,
                    config,
                    service_id=protocol.service_id,
                    started_at=started_at,
                    now=utc_clock(),
                    state="RUNNING",
                )
                reason = result.get("non_retryable_failure") if hard_cutoff else None
                if reason:
                    completed[-1]["non_retryable_failure"] = reason
                save_checkpoint("RUNNING", budget.used)
                if reason:
                    stop_reason = {"DeadlineReached": "IMMUTABLE_DEADLINE", "OwnerStop": "OWNER_STOP"}.get(
                        str(reason), str(reason)
                    )
                    break

            supervisor.assert_healthy()
            if v7:
                quiesce_services()
                with store.transaction():
                    # Fail closed if a crash lands between final evidence and SQLite STOPPED.
                    save_checkpoint("FINALIZING_NO_RESUME", budget.used)
                    database_integrity_before_release = store.integrity_check()
                    _write_json_atomic(
                        evidence_root / "operational-final.json",
                        {
                            "schema": "RAGNATELA_R6_5_5_FENCED_FINAL_V1",
                            "run_id": run_id,
                            "ownership_generation": generation,
                            "sqlite_integrity": database_integrity_before_release,
                            "stop_reason": stop_reason,
                            "completed_arms": completed,
                            "monotonic_deadline": deadline_monotonic,
                            "transmission": hard_budget.summary(),
                        },
                    )
            for lifecycle_state in ("STOP_REQUESTED", "FINAL_CHECKPOINT", "STOPPED"):
                _heartbeat(
                    store,
                    config,
                    service_id=protocol.service_id,
                    started_at=started_at,
                    now=utc_clock(),
                    state=lifecycle_state,
                )
            if not v7:
                database_integrity_before_release = store.integrity_check()
            if v7:
                with store.transaction():
                    save_checkpoint("STOPPED", budget.used)
            elif hard_cutoff:
                save_checkpoint("STOPPED", budget.used)
        if v7 and ownership.fence is not None:
            raise OwnershipLostError("V7 generation was not released by its original owner")
    except BaseException as exc:
        if v7:
            kind = "OWNERSHIP_LOST" if isinstance(exc, OwnershipLostError) else "ABRUPT_OR_FAILED_SHUTDOWN"
            _v7_incident(evidence_root, run_id, kind, exc, budget=hard_budget)
        raise
    finally:
        for code, handler in previous_handlers.items():
            try:
                signal.signal(code, handler)
            except (ValueError, OSError):
                pass

    finished_at = utc_clock().astimezone(UTC)
    final_verify = _final_verify(config.database_path, protocol.service_id)
    transmission_summary = hard_budget.summary() if hard_budget is not None else {}
    result = {
        "schema": protocol.result_schema,
        "classification": (
            f"{protocol.classification_prefix}_LIVE_AB_MECHANICAL_COMPLETE"
            if len(completed) == len(protocol.schedule())
            and all(row["status"] == "SUCCESS" for row in completed)
            else f"{protocol.classification_prefix}_LIVE_AB_INTERRUPTED_OR_FAILED"
        ),
        "run_id": run_id,
        "candidate_commit": candidate_commit,
        "candidate_tree": candidate_tree,
        "protocol": protocol.identity,
        "protocol_fingerprint": protocol.fingerprint,
        "receipt_sha256": preflight_evidence.receipt_sha256,
        "started_at": _iso(started_at),
        "finished_at": _iso(finished_at),
        "immutable_deadline": _iso(deadline),
        "monotonic_elapsed_seconds": round(monotonic() - started_monotonic, 6),
        "stop_reason": stop_reason,
        "completed_arms": completed,
        "transmitted_gets": transmission_summary.get("confirmed_http_writes", budget.used),
        **transmission_summary,
        "maximum_transmitted_gets": R65_MAX_GET_ATTEMPTS,
        "database_integrity_before_release": database_integrity_before_release,
        "final_verification": final_verify,
        "live_reliability_conclusion": "NOT_ESTABLISHED_BY_MECHANICAL_QUALIFICATION_ALONE",
    }
    if v7:
        result["shutdown"] = "FENCED_STOPPED_AND_OWN_GENERATION_RELEASED"
        result["released_generation"] = generation
    _write_json_atomic(evidence_root / "final-result.json", result)
    if not v7:
        save_checkpoint("STOPPED", budget.used)
    manifest_files = (
        evidence_root / "authorization-receipt.json",
        evidence_root / "preflight.json",
        evidence_root / "get-budget.jsonl",
        evidence_root / "checkpoint.json",
        evidence_root / "final-result.json",
        evidence_root / "operational-final.json" if v7 else config.database_path,
    )
    _write_json_atomic(
        evidence_root / "evidence-manifest.json",
        {
            "schema": protocol.manifest_schema,
            "run_id": run_id,
            "created_at": _iso(utc_clock()),
            "files": {
                str(path.resolve()): sha256(path.read_bytes()).hexdigest()
                for path in manifest_files
                if path.exists()
            },
        },
    )
    return result


def run_from_cli(
    *,
    receipt_path: Path,
    run_id: str,
    state_root: Path,
    evidence_root: Path,
    repository_root: Path,
    candidate_commit: str,
    candidate_tree: str,
    resume: bool = False,
    protocol_type: type[R651Protocol] = R651Protocol,
) -> dict[str, Any]:
    return run_live_ab(
        receipt_path=receipt_path,
        run_id=run_id,
        state_root=state_root,
        evidence_root=evidence_root,
        repository_root=repository_root,
        candidate_commit=candidate_commit,
        candidate_tree=candidate_tree,
        resume=resume,
        protocol_type=protocol_type,
    )


__all__ = [
    "R651_AUTHORIZATION_SCHEMA",
    "R651_PROTOCOL_ID",
    "R652_AUTHORIZATION_SCHEMA",
    "R652_PROTOCOL_ID",
    "ClockEvidence",
    "DurableRequestBudget",
    "PreflightEvidence",
    "R651Protocol",
    "R652Protocol",
    "authorization_draft",
    "default_conflict_probe",
    "preflight",
    "resume_preflight",
    "run_live_ab",
    "validate_authorization",
]
