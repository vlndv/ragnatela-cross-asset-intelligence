"""R6.9 offline launcher audit and a pre-credential decision boundary."""

from __future__ import annotations

import math
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import (
    ActiveOwnershipError,
    CollectorOwnership,
    OwnershipLostError,
    OwnershipSupervisor,
)
from ragnatela.r6_9_attestation import attest_launch, verify_runtime_tree
from ragnatela.r6_9_audit import AuditPersistenceError, AuditStore, ReplayBlocked
from ragnatela.r6_9_consent import ConsentError
from ragnatela.scoped_resources import ResourceUnavailable, reserve_evidence_root
from ragnatela.windows_clock_safety import MAX_SAMPLE_AGE_SECONDS, MAX_SYNC_AGE_SECONDS, windows_clock_probe

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from contextlib import AbstractContextManager
    from pathlib import Path

    from ragnatela.r6_9_attestation import Attestation
    from ragnatela.r6_9_consent import LaunchBinding, VerifiedConsent
    from ragnatela.windows_clock_safety import ClockEvidence


class AdmissionDenied(RuntimeError):
    """A bounded R6.9 gate failed before any credential access."""


def _now() -> datetime:
    return datetime.now(UTC)


def require_current_clock(evidence: ClockEvidence, now: datetime) -> None:
    try:
        sampled = datetime.fromisoformat(evidence.sampled_utc or "")
        synced = datetime.fromisoformat(evidence.last_sync_utc or "")
        sample_age = (now - sampled).total_seconds()
        sync_age = (now - synced).total_seconds()
    except (TypeError, ValueError) as exc:
        raise AdmissionDenied("CLOCK_UNSYNCHRONIZED") from exc
    if (
        not evidence.synchronized
        or evidence.last_sync_error != 0
        or evidence.leap_indicator != 0
        or evidence.stratum is None
        or not 1 <= evidence.stratum <= 15
        or not evidence.source.strip()
        or evidence.source.casefold()
        in {"unknown", "unspecified", "free-running system clock", "local cmos clock"}
        or not math.isfinite(evidence.absolute_offset_seconds)
        or not 0 <= evidence.absolute_offset_seconds <= 2
        or not 0 <= sample_age <= MAX_SAMPLE_AGE_SECONDS
        or not 0 <= sync_age <= MAX_SYNC_AGE_SECONDS
        or synced > sampled
    ):
        raise AdmissionDenied("CLOCK_UNSYNCHRONIZED")


@contextmanager
def reserve_fresh_v7_resources(binding: LaunchBinding) -> Iterator[Callable[[], None]]:
    """Hold the original evidence and SQLite fences during admission."""
    with reserve_evidence_root(binding.evidence_root):
        if binding.state_root.exists() or binding.evidence_root.exists():
            raise ResourceUnavailable("fresh run roots required")
        binding.evidence_root.mkdir(exist_ok=False)
        lease = CollectorOwnership(
            binding.state_root / "ragnatela.sqlite3",
            binding.state_root / "collector.lease.json",
            stale_seconds=120,
        )
        with lease:
            if lease.fence is None:
                raise OwnershipLostError("ownership did not return a fence")
            with (
                ObservatoryStore.open_collector(lease.database_path, lease.fence) as store,
                OwnershipSupervisor(lease, interval_seconds=15) as supervisor,
            ):

                def recheck() -> None:
                    supervisor.assert_healthy()
                    with store.transaction():
                        pass

                yield recheck


def _outcome(decision: str, reason: str, phase: str, attempt: str) -> dict[str, str | bool]:
    return {
        "decision": decision,
        "reason_code": reason,
        "last_phase": phase,
        "attempt_id": attempt,
        "credential_accessed": False,
        "network_transmitted": False,
    }


def run_offline_diagnostic(binding: LaunchBinding, repository: Path) -> dict[str, str | bool]:
    """Actual console/module route. It has no credential, consent or transport callback."""
    attempt = uuid4().hex
    audit_failure = None
    try:
        audit = AuditStore(binding)
    except AuditPersistenceError as exc:
        audit = None
        audit_failure = str(exc)
    evidence: list[Mapping[str, Any]] = []
    try:
        tree = verify_runtime_tree(repository, binding)
    except Exception:  # noqa: BLE001 - caller receives fixed diagnostics, not Git or OS paths
        launch = "RUNTIME_TREE_UNVERIFIED"
    else:
        launch = "RUNTIME_TREE_VERIFIED"
        evidence.append({"runtime_tree_sha256": tree})
    evidence.append({"code": launch})
    host = attest_launch(binding)
    evidence.extend(host.provenance)
    evidence.append({"code": host.reason})
    try:
        clock = windows_clock_probe()
        require_current_clock(clock, _now())
    except Exception:  # noqa: BLE001 - diagnostic intentionally excludes external exception text
        time_code = "CLOCK_UNSYNCHRONIZED"
    else:
        time_code = "CLOCK_VERIFIED"
    evidence.append({"clock": time_code})
    reason = (
        launch
        if launch != "RUNTIME_TREE_VERIFIED"
        else host.reason
        if not host.passed
        else time_code
        if time_code != "CLOCK_VERIFIED"
        else "OFFLINE_DIAGNOSTIC_ONLY"
    )
    decision = "PREFLIGHT_INCONCLUSIVE" if reason == "OFFLINE_DIAGNOSTIC_ONLY" else "PREFLIGHT_DENIED"
    # Observations are not admission phases. This route never validates owner consent.
    phase = "BEFORE_AUTHORIZATION"
    summary = {
        "runtime_observation": launch,
        "launcher_observation": host.reason,
        "clock_observation": time_code,
        "backend_attempts": ",".join(
            f"{item['backend']}:{item['code']}"
            for item in host.provenance
            if "backend" in item and "code" in item
        ),
    }
    if audit is None:
        # Diagnostic observations can still be taken read-only. They do not
        # substitute for a durable record or reach prospective admission.
        return (
            _outcome(
                "AUDIT_PERSISTENCE_FAILURE", audit_failure or "AUDIT_DIRECTORY_UNAVAILABLE", phase, attempt
            )
            | summary
        )
    try:
        record = audit.record(
            attempt=attempt, decision=decision, phase=phase, reason=reason, provenance=tuple(evidence)
        )
    except (AuditPersistenceError, OSError):
        return _outcome("AUDIT_PERSISTENCE_FAILURE", "AUDIT_PUBLICATION_FAILED", phase, attempt) | summary
    return _outcome(decision, reason, phase, attempt) | summary | {"audit_record": record.name}


def check_first_credential_admission(
    binding: LaunchBinding,
    *,
    verify_authorization: Callable[[], VerifiedConsent],
    verify_executable: Callable[[], str],
    verify_host: Callable[[], Attestation],
    verify_clock: Callable[[], ClockEvidence],
    reserve: Callable[[], AbstractContextManager[Callable[[], None]]],
    transport_ready: Callable[[], None],
    on_admitted: Callable[[], Any],
    now: Callable[[], datetime] = _now,
) -> Any:
    """Offline-testable boundary. No production credential loader is wired to it."""
    attempt = uuid4().hex
    phase = "BEFORE_AUTHORIZATION"
    audit = AuditStore(binding)
    traces: list[Mapping[str, Any]] = []
    try:
        consent = verify_authorization()
        consent.require_current(now())
        attempt_number = audit.claim_attempt(attempt, consent)
        traces.append({"attempt": attempt_number})
        phase = "AUTHORIZATION_VALIDATED"
        traces.append({"runtime_tree_sha256": verify_executable()})
        host = verify_host()
        traces.extend(host.provenance)
        if not host.passed:
            raise AdmissionDenied(host.reason)
        phase = "HOST_IDENTITY_CHECKED"
        require_current_clock(verify_clock(), now())
        traces.append({"clock": "CLOCK_VERIFIED"})
        phase = "CLOCK_CHECKED"
        with reserve() as still_owns:
            phase = "OWNERSHIP_ACQUIRED"
            still_owns()
            transport_ready()
            current_clock = verify_clock()
            require_current_clock(current_clock, now())
            traces.append({"clock": "CLOCK_VERIFIED_BEFORE_CREDENTIAL"})
            consent.require_current(now())
            audit.consume(attempt, consent)
            audit.record(
                attempt=attempt,
                decision="PREFLIGHT_PASS",
                phase=phase,
                reason="READY_BEFORE_CREDENTIAL",
                provenance=tuple(traces),
            )
            audit.require_protected()
            still_owns()
            transport_ready()
            require_current_clock(current_clock, now())
            consent.require_current(now())
            # The callback sits outside denial handling, which must never falsely
            # report that a credential boundary was not crossed.
            phase = "CREDENTIAL_BOUNDARY"
            return on_admitted()
    except AuditPersistenceError:
        raise  # No second write into failed audit storage.
    except Exception as exc:
        if phase == "CREDENTIAL_BOUNDARY":
            raise
        if isinstance(exc, ConsentError):
            reason = exc.code
        elif isinstance(exc, (AdmissionDenied, ReplayBlocked)):
            reason = str(exc)
        elif isinstance(exc, (ActiveOwnershipError, OwnershipLostError)):
            reason = "OWNERSHIP_CONFLICT"
        elif isinstance(exc, ResourceUnavailable):
            reason = "RESOURCE_CONFLICT"
        else:
            reason = {
                "BEFORE_AUTHORIZATION": "AUTHORIZATION_INVALID",
                "AUTHORIZATION_VALIDATED": "RUNTIME_OR_DISCOVERY_UNVERIFIED",
                "HOST_IDENTITY_CHECKED": "CLOCK_UNSYNCHRONIZED",
                "CLOCK_CHECKED": "RESOURCE_CONFLICT",
                "OWNERSHIP_ACQUIRED": "FINAL_ADMISSION_UNVERIFIED",
            }[phase]
        if reason == "CLOCK_UNSYNCHRONIZED":
            traces.append({"clock": reason})
        audit.record(
            attempt=attempt,
            decision="PREFLIGHT_DENIED",
            phase=phase,
            reason=reason,
            provenance=tuple(traces),
        )
        raise AdmissionDenied(reason) from None
