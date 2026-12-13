"""Command-line entry point for offline inspection and opt-in local serving."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from ragnatela.api import create_app, route_payload
from ragnatela.canonical import canonical_json_bytes
from ragnatela.config import ServiceConfig
from ragnatela.endurance import EndurancePlan, run_bounded_endurance
from ragnatela.historical_playback import replay_interval
from ragnatela.live_processing import LiveRelationshipProcessor
from ragnatela.logging_support import configure_logging
from ragnatela.observatory_analytics import persist_pair_relationships
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_providers import ASSET_UNIVERSE
from ragnatela.observatory_service import CollectorService, request_graceful_stop
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import CollectorOwnership, OwnershipSupervisor
from ragnatela.provider_check import check_oanda_read_only
from ragnatela.provider_registry import configured_providers
from ragnatela.r6_5_2_runner import run_from_cli as run_r6_5_2_live_ab
from ragnatela.r6_5_3_runner import run_from_cli as run_r6_5_3_live_ab
from ragnatela.r6_5_4_runner import run_from_cli as run_r6_5_4_live_ab
from ragnatela.r6_5_5_runner import run_from_cli as run_r6_5_5_live_ab
from ragnatela.r6_5_5_v7_runner import run_from_cli as run_r6_5_5_v7_live_ab
from ragnatela.r6_endurance import (
    R6_FULL_DURATION_SECONDS,
    R6_SMOKE_AUTHORIZATION,
    R6EndurancePlan,
    run_r6_qualification,
)
from ragnatela.research_memory import answer_question
from ragnatela.scoped_resources import ExclusiveWSGIServer
from ragnatela.service_spec import (
    linux_systemd_unit,
    windows_r6_qualification_task_xml,
    windows_task_xml,
)
from ragnatela.supervised_qualification import SupervisedSchedule, run_supervised_qualification
from ragnatela.temporal_graph import TemporalGraph
from ragnatela.terminal_dashboard import run_dashboard


class StructuredRequestHandler(WSGIRequestHandler):
    """Avoid logging request targets or query strings that may contain secrets."""

    def log_message(self, format: str, *args: object) -> None:
        logging.getLogger("ragnatela.service").info(
            "http_request",
            extra={"structured_fields": {"status": args[1] if len(args) > 1 else "UNKNOWN"}},
        )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="ragnatela")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("health")
    commands.add_parser("sources")
    commands.add_parser("assets")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    serve.add_argument("--database", help="explicit absolute read-only observatory database")
    run = commands.add_parser("observatory-run", help="run the independent collector")
    run.add_argument("--once", action="store_true", help="perform one configured collection cycle")
    run.add_argument("--state-root", help="explicit absolute observatory state directory")
    endurance = commands.add_parser("endurance-run", help="run an explicitly authorized fixed window")
    endurance.add_argument("--run-id", required=True)
    endurance.add_argument("--duration-seconds", required=True, type=float)
    endurance.add_argument("--poll-seconds", type=float, default=60.0)
    endurance.add_argument("--sample-seconds", type=float, default=30.0)
    endurance.add_argument("--checkpoint-seconds", type=float, default=300.0)
    endurance.add_argument("--authorization", required=True)
    endurance.add_argument("--state-root", required=True)
    endurance.add_argument("--evidence-root", required=True)
    qualification = commands.add_parser(
        "qualification-run", help="run the fixed R5.1 supervised qualification"
    )
    qualification.add_argument("--run-id", required=True)
    qualification.add_argument("--authorization", required=True)
    qualification.add_argument("--state-root", required=True)
    qualification.add_argument("--evidence-root", required=True)
    qualification.add_argument("--api-port", required=True, type=int)
    r6 = commands.add_parser(
        "r6-qualification-run", help="run a receipt-gated R6 smoke or fixed 24-hour qualification"
    )
    r6.add_argument("--run-id", required=True)
    r6.add_argument("--mode", choices=("smoke", "24h"), required=True)
    r6.add_argument("--duration-seconds", type=float)
    r6.add_argument("--state-root", required=True)
    r6.add_argument("--evidence-root", required=True)
    r6.add_argument("--authorization-receipt")
    r6.add_argument("--candidate-commit", required=True)
    r6.add_argument("--api-port", type=int, default=0)
    r6.add_argument("--resume", action="store_true")
    r651 = commands.add_parser(
        "r6-5-1-live-ab-run", help="run one receipt-gated bounded OANDA transport comparison"
    )
    r651.add_argument("--run-id", required=True)
    r651.add_argument("--state-root", required=True)
    r651.add_argument("--evidence-root", required=True)
    r651.add_argument("--authorization-receipt", required=True)
    r651.add_argument("--repository-root", required=True)
    r651.add_argument("--candidate-commit", required=True)
    r651.add_argument("--candidate-tree", required=True)
    r651.add_argument("--resume", action="store_true")
    r652 = commands.add_parser(
        "r6-5-2-live-ab-run", help="run the V3 receipt-gated bounded OANDA transport comparison"
    )
    r652.add_argument("--run-id", required=True)
    r652.add_argument("--state-root", required=True)
    r652.add_argument("--evidence-root", required=True)
    r652.add_argument("--authorization-receipt", required=True)
    r652.add_argument("--repository-root", required=True)
    r652.add_argument("--candidate-commit", required=True)
    r652.add_argument("--candidate-tree", required=True)
    r652.add_argument("--resume", action="store_true")
    r653 = commands.add_parser(
        "r6-5-3-live-ab-run",
        help="run the V4 receipt-gated bounded OANDA transport comparison",
        allow_abbrev=False,
    )
    r653.add_argument("--run-id", required=True)
    r653.add_argument("--state-root", required=True)
    r653.add_argument("--evidence-root", required=True)
    r653.add_argument("--authorization-receipt", required=True)
    r653.add_argument("--repository-root", required=True)
    r653.add_argument("--candidate-commit", required=True)
    r653.add_argument("--candidate-tree", required=True)
    r653.add_argument("--resume", action="store_true")
    r654 = commands.add_parser(
        "r6-5-4-live-ab-run",
        help="run the V5 receipt-gated bounded OANDA transport comparison",
        allow_abbrev=False,
    )
    r654.add_argument("--run-id", required=True)
    r654.add_argument("--state-root", required=True)
    r654.add_argument("--evidence-root", required=True)
    r654.add_argument("--authorization-receipt", required=True)
    r654.add_argument("--repository-root", required=True)
    r654.add_argument("--candidate-commit", required=True)
    r654.add_argument("--candidate-tree", required=True)
    r654.add_argument("--resume", action="store_true")
    for command, description in (
        ("r6-5-5-live-ab-run", "run the V6 receipt-gated comparison with a monotonic TLS write guard"),
        ("r6-5-5-v7-live-ab-run", "run the V7 receipt-gated comparison with bounded writes and shutdown"),
    ):
        collector = commands.add_parser(command, help=description, allow_abbrev=False)
        for flag in (
            "--run-id",
            "--state-root",
            "--evidence-root",
            "--authorization-receipt",
            "--repository-root",
            "--candidate-commit",
            "--candidate-tree",
        ):
            collector.add_argument(flag, required=True)
        collector.add_argument("--resume", action="store_true")
    audit = commands.add_parser(
        "r6-9-preflight", help="record an offline Windows launcher and clock diagnostic", allow_abbrev=False
    )
    for flag in (
        "--run-id",
        "--state-root",
        "--evidence-root",
        "--audit-root",
        "--repository-root",
        "--candidate-commit",
        "--candidate-tree",
    ):
        audit.add_argument(flag, required=True)
    commands.add_parser("observatory-status")
    commands.add_parser("observatory-stop")
    commands.add_parser("provider-health")
    provider_check = commands.add_parser("provider-check", help="bounded secret-safe provider diagnostic")
    provider_check.add_argument("--provider", choices=("oanda",), required=True)
    provider_check.add_argument("--read-only", action="store_true", required=True)
    commands.add_parser("dashboard")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("instrument")
    inspect.add_argument("--start")
    inspect.add_argument("--end")
    inspect.add_argument("--as-of")
    for name in ("correlations", "divergences", "regimes"):
        query = commands.add_parser(name)
        query.add_argument("--as-of")
    graph = commands.add_parser("graph")
    graph.add_argument("--at", required=True)
    graph.add_argument("--known-at")
    replay = commands.add_parser("replay")
    replay.add_argument("--start", required=True)
    replay.add_argument("--end", required=True)
    replay.add_argument("--known-at")
    research = commands.add_parser("research")
    research.add_argument("--question", required=True)
    research.add_argument("--as-of", required=True)
    analyze = commands.add_parser("analyze")
    analyze.add_argument("--left", required=True)
    analyze.add_argument("--right", required=True)
    analyze.add_argument("--start", required=True)
    analyze.add_argument("--as-of", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--destination", required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--source", required=True)
    specification = commands.add_parser("service-spec")
    specification.add_argument("--platform", choices=("windows", "linux"), required=True)
    specification.add_argument("--executable", required=True)
    specification.add_argument("--principal-id", help="dedicated least-privilege Windows account SID")
    specification.add_argument("--working-directory")
    r6_specification = commands.add_parser("r6-task-spec")
    r6_specification.add_argument("--executable", required=True)
    r6_specification.add_argument("--principal-id", required=True)
    r6_specification.add_argument("--state-root", required=True)
    r6_specification.add_argument("--evidence-root", required=True)
    r6_specification.add_argument("--authorization-receipt", required=True)
    r6_specification.add_argument("--run-id", required=True)
    r6_specification.add_argument("--candidate-commit", required=True)
    r6_specification.add_argument("--api-port", required=True, type=int)
    r6_specification.add_argument("--working-directory")
    return result


def _datetime(value: str | None, *, default: datetime | None = None) -> datetime | None:
    if value is None:
        return default
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps must include a UTC offset")
    return parsed.astimezone(UTC)


def _write(payload: object) -> int:
    sys.stdout.buffer.write(canonical_json_bytes(payload) + b"\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "r6-9-preflight":
        from ragnatela.r6_9_consent import LaunchBinding
        from ragnatela.r6_9_preflight import run_offline_diagnostic

        try:
            binding = LaunchBinding(
                args.candidate_commit,
                args.candidate_tree,
                args.run_id,
                Path(args.state_root),
                Path(args.evidence_root),
                Path(args.audit_root),
            )
        except (ValueError, OSError):
            _write(
                {
                    "decision": "AUDIT_PERSISTENCE_FAILURE",
                    "reason_code": "AUDIT_SCOPE_UNVERIFIED",
                    "last_phase": "BEFORE_AUTHORIZATION",
                    "credential_accessed": False,
                    "network_transmitted": False,
                }
            )
            return 2
        result = run_offline_diagnostic(binding, Path(args.repository_root))
        _write(result)
        return 2 if result["decision"] == "AUDIT_PERSISTENCE_FAILURE" else 1
    if args.command in {"health", "sources", "assets"}:
        _, payload = route_payload(f"/v1/{args.command}")
        return _write(payload)
    if args.command != "serve":
        observatory = ObservatoryConfig.from_environment()
        if (
            args.command
            in {
                "observatory-run",
                "endurance-run",
                "qualification-run",
                "r6-qualification-run",
                "r6-5-1-live-ab-run",
                "r6-5-2-live-ab-run",
                "r6-5-3-live-ab-run",
                "r6-5-4-live-ab-run",
                "r6-5-5-live-ab-run",
                "r6-5-5-v7-live-ab-run",
            }
            and args.state_root
        ):
            root = Path(args.state_root)
            if not root.is_absolute():
                raise ValueError("--state-root must be absolute")
            observatory = replace(observatory, state_root=root)
        if args.command == "observatory-run":
            providers = configured_providers()
            service = CollectorService(observatory, providers, processor=LiveRelationshipProcessor())
            if args.once:
                observatory.ensure_directories()
                ownership = CollectorOwnership(
                    observatory.database_path,
                    observatory.lease_path,
                    stale_seconds=observatory.lease_stale_seconds,
                )
                with (
                    ownership,
                    ObservatoryStore.open_collector(
                        observatory.database_path,
                        ownership.fence,  # type: ignore[arg-type]
                    ) as store,
                    OwnershipSupervisor(
                        ownership, interval_seconds=observatory.heartbeat_seconds
                    ) as supervisor,
                ):
                    service._ownership_supervisor = supervisor
                    return _write(service.run_once(store, heartbeat_state="STOPPED"))
            service.run_forever()
            return 0
        if args.command == "endurance-run":
            evidence_root = Path(args.evidence_root)
            if not evidence_root.is_absolute():
                raise ValueError("--evidence-root must be absolute")
            plan = EndurancePlan(
                run_id=args.run_id,
                duration_seconds=args.duration_seconds,
                poll_seconds=args.poll_seconds,
                sample_seconds=args.sample_seconds,
                checkpoint_seconds=args.checkpoint_seconds,
                authorization=args.authorization,
            )
            return _write(
                run_bounded_endurance(
                    plan=plan,
                    config=replace(observatory, poll_seconds=args.poll_seconds),
                    providers=configured_providers(),
                    evidence_root=evidence_root,
                )
            )
        if args.command == "qualification-run":
            if args.authorization != "R5_BOUNDED_SUPERVISED":
                raise PermissionError("explicit R5_BOUNDED_SUPERVISED authorization is required")
            evidence_root = Path(args.evidence_root)
            if not evidence_root.is_absolute():
                raise ValueError("--evidence-root must be absolute")
            return _write(
                run_supervised_qualification(
                    run_id=args.run_id,
                    config=replace(observatory, poll_seconds=60.0),
                    evidence_root=evidence_root,
                    schedule=SupervisedSchedule(),
                    api_port=args.api_port,
                )
            )
        if args.command == "r6-qualification-run":
            evidence_root = Path(args.evidence_root)
            if not evidence_root.is_absolute():
                raise ValueError("--evidence-root must be absolute")
            mode = args.mode.upper()
            duration = (
                R6_FULL_DURATION_SECONDS
                if mode == "24H"
                else (args.duration_seconds if args.duration_seconds is not None else 120.0)
            )
            if mode == "24H" and args.duration_seconds not in {None, R6_FULL_DURATION_SECONDS}:
                raise ValueError("24h mode duration is frozen at 86,400 seconds")
            plan = R6EndurancePlan(
                run_id=args.run_id,
                mode=mode,
                duration_seconds=duration,
                poll_seconds=60.0 if mode == "24H" else min(5.0, duration),
                sample_seconds=30.0 if mode == "24H" else min(2.0, duration),
                checkpoint_seconds=300.0 if mode == "24H" else min(5.0, duration),
                reader_probe_seconds=300.0 if mode == "24H" else min(5.0, duration),
                backup_seconds=21_600.0 if mode == "24H" else max(0.01, duration / 2),
                candidate_commit=args.candidate_commit,
                api_port=args.api_port,
                authorization=R6_SMOKE_AUTHORIZATION if mode == "SMOKE" else None,
                authorization_receipt=(
                    Path(args.authorization_receipt) if args.authorization_receipt else None
                ),
            )
            return _write(
                run_r6_qualification(
                    plan=plan,
                    config=replace(observatory, poll_seconds=plan.poll_seconds),
                    providers=configured_providers(),
                    evidence_root=evidence_root,
                    resume=args.resume,
                )
            )
        if args.command in {
            "r6-5-1-live-ab-run",
            "r6-5-2-live-ab-run",
            "r6-5-3-live-ab-run",
            "r6-5-4-live-ab-run",
            "r6-5-5-live-ab-run",
            "r6-5-5-v7-live-ab-run",
        }:
            evidence_root = Path(args.evidence_root)
            receipt = Path(args.authorization_receipt)
            repository_root = Path(args.repository_root)
            if not all(path.is_absolute() for path in (evidence_root, receipt, repository_root)):
                raise ValueError("R6.5 live comparison paths must be absolute")
            runner = {
                "r6-5-3-live-ab-run": run_r6_5_3_live_ab,
                "r6-5-4-live-ab-run": run_r6_5_4_live_ab,
                "r6-5-5-live-ab-run": run_r6_5_5_live_ab,
                "r6-5-5-v7-live-ab-run": run_r6_5_5_v7_live_ab,
            }.get(args.command, run_r6_5_2_live_ab)
            return _write(
                runner(
                    receipt_path=receipt,
                    run_id=args.run_id,
                    state_root=Path(args.state_root),
                    evidence_root=evidence_root,
                    repository_root=repository_root,
                    candidate_commit=args.candidate_commit,
                    candidate_tree=args.candidate_tree,
                    resume=args.resume,
                )
            )
        if args.command == "observatory-stop":
            return _write({"status": "STOP_REQUESTED", "path": str(request_graceful_stop(observatory))})
        if args.command == "provider-health":
            providers = configured_providers()
            status = {"state": "NOT_STARTED"}
            requests: list[dict[str, object]] = []
            if observatory.database_path.exists():
                with ObservatoryStore.open_read_only(observatory.database_path) as store:
                    status = store.service_status()
                    requests = store.provider_requests(limit=50)
            return _write(
                {
                    "service": status,
                    "assets": ASSET_UNIVERSE,
                    "configured_providers": [provider.provider_id for provider in providers],
                    "recent_requests": requests,
                }
            )
        if args.command == "provider-check":
            return _write(check_oanda_read_only())
        if args.command == "dashboard":
            run_dashboard(observatory.database_path)
            return 0
        if args.command == "service-spec":
            if args.platform == "windows" and not args.principal_id:
                raise ValueError("--principal-id is required for a least-privilege Windows task")
            content = (
                windows_task_xml(
                    executable=Path(args.executable),
                    state_root=observatory.state_root,
                    principal_id=args.principal_id,
                    working_directory=Path(args.working_directory) if args.working_directory else None,
                )
                if args.platform == "windows"
                else linux_systemd_unit(executable=Path(args.executable), state_root=observatory.state_root)
            )
            sys.stdout.write(content)
            return 0
        if args.command == "r6-task-spec":
            content = windows_r6_qualification_task_xml(
                executable=Path(args.executable),
                state_root=Path(args.state_root),
                evidence_root=Path(args.evidence_root),
                authorization_receipt=Path(args.authorization_receipt),
                principal_id=args.principal_id,
                run_id=args.run_id,
                candidate_commit=args.candidate_commit,
                api_port=args.api_port,
                working_directory=Path(args.working_directory) if args.working_directory else None,
            )
            sys.stdout.write(content)
            return 0
        if args.command == "restore":
            restored = ObservatoryStore.restore(
                backup=Path(args.source), destination=observatory.database_path
            )
            return _write({"status": "RESTORED", "path": str(restored)})
        if not observatory.database_path.exists():
            return _write({"status": "UNAVAILABLE", "reason": "OBSERVATORY_DATABASE_NOT_FOUND"})
        read_only = args.command not in {"analyze", "backup"}
        with (
            ObservatoryStore.open_read_only(observatory.database_path)
            if read_only
            else ObservatoryStore(observatory.database_path)
        ) as store:
            if args.command == "observatory-status":
                return _write(store.service_status())
            if args.command == "inspect":
                as_of = _datetime(args.as_of, default=datetime.now(UTC))
                return _write(
                    {
                        "instrument": args.instrument,
                        "observations": store.observations(
                            instrument=args.instrument,
                            start=_datetime(args.start),
                            end=_datetime(args.end),
                            available_as_of=as_of,
                        ),
                    }
                )
            if args.command in {"correlations", "divergences", "regimes"}:
                kind = {"correlations": "CORRELATION", "divergences": "DIVERGENCE", "regimes": "REGIME"}[
                    args.command
                ]
                return _write(
                    {
                        "kind": kind,
                        "relationships": store.relationships(
                            as_of=_datetime(args.as_of, default=datetime.now(UTC)),
                            kind=kind,
                        ),
                    }
                )
            if args.command == "graph":
                at = _datetime(args.at)
                assert at is not None
                return _write(TemporalGraph(store).snapshot(valid_at=at, known_at=_datetime(args.known_at)))
            if args.command == "replay":
                start, end = _datetime(args.start), _datetime(args.end)
                assert start is not None and end is not None
                return _write(replay_interval(store, start=start, end=end, known_at=_datetime(args.known_at)))
            if args.command == "research":
                as_of = _datetime(args.as_of)
                assert as_of is not None
                return _write(answer_question(store, args.question, as_of=as_of))
            if args.command == "analyze":
                start, as_of = _datetime(args.start), _datetime(args.as_of)
                assert start is not None and as_of is not None
                records = persist_pair_relationships(
                    store,
                    left_instrument=args.left,
                    right_instrument=args.right,
                    start=start,
                    as_of=as_of,
                )
                graph = TemporalGraph(store)
                for record in records:
                    graph.record(record)
                return _write({"relationships": [record.payload() for record in records]})
            if args.command == "backup":
                destination = store.backup(Path(args.destination))
                return _write(
                    {
                        "status": "BACKUP_CREATED",
                        "path": str(destination),
                        "integrity": store.integrity_check(),
                    }
                )
        raise AssertionError("unhandled observatory command")
    config = ServiceConfig.from_environment()
    host = args.host or config.host
    port = args.port or config.port
    validated = ServiceConfig(host=host, port=port, data_root=config.data_root)
    logger = configure_logging()
    logger.info(
        "service_start",
        extra={"structured_fields": {"host": validated.host, "port": validated.port}},
    )
    observatory = ObservatoryConfig.from_environment()
    database_path = Path(args.database).resolve() if args.database else observatory.database_path
    if args.database and not Path(args.database).is_absolute():
        raise ValueError("--database must be absolute")
    api_token = os.environ.get("RAGNATELA_API_TOKEN")
    if database_path.exists() and not api_token:
        raise ValueError("RAGNATELA_API_TOKEN is required when serving Market Memory")
    provider_token = os.environ.get("RAGNATELA_OANDA_API_TOKEN")
    if api_token and provider_token and api_token == provider_token:
        raise ValueError("API token must not reuse provider credentials")
    served_database = database_path if database_path.exists() else None
    with make_server(
        validated.host,
        validated.port,
        create_app(database_path=served_database, api_token=api_token),
        server_class=ExclusiveWSGIServer,
        handler_class=StructuredRequestHandler,
    ) as server:
        server.serve_forever()
    return 0
