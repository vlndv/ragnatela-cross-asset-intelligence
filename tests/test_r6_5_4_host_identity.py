import json
import threading
from dataclasses import replace
from subprocess import list2cmdline

import pytest

from ragnatela import cli, r6_5_1_runner
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import ActiveOwnershipError, CollectorOwnership
from ragnatela.process_conflicts import ProcessClassification as C
from ragnatela.process_conflicts_v4 import R653_COMMAND, RuntimeIdentity, classify_conflicts_v4
from ragnatela.process_conflicts_v5 import R654_COMMAND, audit_conflicts_v5, classify_conflicts_v5
from ragnatela.r6_5_3_runner import R653Protocol
from ragnatela.r6_5_4_runner import R654Protocol, authorization_draft, validate_authorization
from ragnatela.r6_5_live_ab import AuthorizationError
from ragnatela.windows_process_discovery import (
    _FILETIME_EPOCH,
    DiscoveryError,
    DiscoverySnapshot,
    NativeRecord,
    ProviderUnavailable,
    _parse_provider,
    discover_windows_v5,
)
from tests.test_r6_2_lease_safety import _observation
from tests.test_r6_5_2_conflict_probe import write_ownership
from tests.test_r6_5_3_launch_chain import BASE, LAUNCHER, NOW, PY, SHELL, record

RUN = "R6-5-4-OFFLINE-SYNTHETIC"
APP = r"C:\fixture\another service\.venv\Scripts\python.exe"
APP_HOME = r"D:\Application Runtime\cpython-3.14"
APP_BASE = APP_HOME + r"\python.exe"


def _ticks(moment):
    delta = moment - _FILETIME_EPOCH
    return (delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10


@pytest.fixture
def layout(tmp_path):
    root = tmp_path / "proof state"
    args = (R654_COMMAND, "--run-id", RUN, "--state-root", str(root))
    shell = record(1, 0, SHELL, (SHELL, "-NoProfile"), age=20)
    launch = record(2, 1, LAUNCHER, (LAUNCHER, *args), age=4)
    shim = record(3, 2, PY, (PY, LAUNCHER, *args), age=3)
    worker = record(4, 3, BASE, (BASE, LAUNCHER, *args), age=2)
    return root, args, (shell, launch, shim, worker)


def _native(rows):
    return tuple(
        NativeRecord(r.process_id, r.parent_process_id, r.name, _ticks(r.creation_time), r.executable_path, 1)
        for r in rows
    )


def _discover(rows, before=None, after=None, errors=None):
    seq = iter(
        (before if before is not None else _native(rows), after if after is not None else _native(rows))
    )
    events = []

    def provider(backend):
        events.append(backend)
        if errors and backend in errors:
            raise errors[backend]
        return rows

    return discover_windows_v5(provider=provider, native=lambda: next(seq)), events


def _snapshot(rows):
    return DiscoverySnapshot(tuple(rows), dict.fromkeys((r.process_id for r in rows), 1), {}, (), ())


def _verdict(root, snapshot, tail, *, runtime=None, read_home=lambda path: APP_HOME):
    return {
        item.process_id: item.classification
        for item in classify_conflicts_v5(
            run_id=RUN,
            state_root=root,
            snapshot=snapshot,
            current_pid=4,
            runtime=runtime or RuntimeIdentity(PY, BASE, tail),
            now=NOW,
            read_venv_home=read_home,
        )
    }


def test_complete_cim_is_reconciled_without_invoking_fallback(layout):
    root, args, rows = layout
    snap, events = _discover(rows)
    assert events == ["CIM"] and snap.attempts == ("CIM:OK",) and not snap.issues
    assert snap.sources[4] == "TOOLHELP_QUERY_LIMITED+CIM"
    assert _verdict(root, snap, (LAUNCHER, *args))[4] is C.SELF_RUNNER


@pytest.mark.parametrize("error", ["ACCESS_DENIED", "PROVIDER_UNAVAILABLE"])
def test_complete_wmi_fallback_requires_exact_same_core_identity(layout, error):
    _, _, rows = layout
    snap, events = _discover(rows, errors={"CIM": ProviderUnavailable(error)})
    assert events == ["CIM", "WMI"] and snap.attempts == (f"CIM:{error}", "WMI:OK")
    assert not snap.issues and snap.sources[4] == "TOOLHELP_QUERY_LIMITED+WMI"


def test_wmi_denial_does_not_treat_native_process_list_as_equivalent(layout):
    root, args, rows = layout
    snap, events = _discover(rows, errors=dict.fromkeys(("CIM", "WMI"), ProviderUnavailable("ACCESS_DENIED")))
    assert events == ["CIM", "WMI"] and "external command lines" in snap.issues[0]
    assert all(r.command_line is None for r in snap.rows)
    assert _verdict(root, snap, (LAUNCHER, *args))[None] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("field", ["creation_time", "executable_path", "command_line"])
def test_fallback_provider_missing_a_mandatory_field_blocks(layout, field):
    _, _, rows = layout
    provider_rows = (*rows[:-1], replace(rows[-1], **{field: None}))
    snap, _ = _discover(
        provider_rows, _native(rows), _native(rows), {"CIM": ProviderUnavailable("ACCESS_DENIED")}
    )
    assert any("PID 4" in issue and "required provider" in issue for issue in snap.issues)


@pytest.mark.parametrize("field", ["creation_time", "name", "executable_path", "parent_process_id"])
def test_cross_backend_conflicts_are_not_merged(layout, field):
    _, _, rows = layout
    vals = {"creation_time": NOW, "name": "other.exe", "executable_path": APP_BASE, "parent_process_id": 19}
    provider_rows = (*rows[:-1], replace(rows[-1], **{field: vals[field]}))
    snap, _ = _discover(
        provider_rows, _native(rows), _native(rows), {"CIM": ProviderUnavailable("ACCESS_DENIED")}
    )
    assert any("PID 4" in issue and "disagree" in issue for issue in snap.issues)


@pytest.mark.parametrize("race", ["exit", "enter", "reuse", "permission"])
def test_native_two_sample_races_fail_closed(layout, race):
    root, args, rows = layout
    before = after = _native(rows)
    if race == "exit":
        after = after[:-1]
    elif race == "enter":
        before = before[:-1]
    elif race == "reuse":
        # One FILETIME tick changes identity even if datetime rendering does not.
        after = (*after[:-1], replace(after[-1], created_ticks=after[-1].created_ticks + 1))
    else:
        after = (*after[:-1], replace(after[-1], image=None))
    snap, _ = _discover(rows, before, after)
    assert any("PID 4" in issue for issue in snap.issues)
    assert _verdict(root, snap, (LAUNCHER, *args))[None] is C.AMBIGUOUS_PROCESS


def test_duplicate_pids_never_choose_first_or_last_record(layout):
    _, _, rows = layout
    with pytest.raises(DiscoveryError, match="duplicate PID"):
        _discover((*rows, rows[-1]), _native(rows), _native(rows))
    with pytest.raises(DiscoveryError, match="duplicate PID"):
        _discover(rows, (*_native(rows), _native(rows)[-1]), _native(rows))


def test_unknown_backend_failure_never_triggers_fallback(layout):
    _, _, rows = layout
    with pytest.raises(DiscoveryError, match="malformed"):
        _discover(
            rows, errors={"CIM": DiscoveryError("malformed"), "WMI": AssertionError("must not call WMI")}
        )


@pytest.mark.parametrize("payload", ["[]", '{"unexpected":1}', '[{"ProcessId":4}]', "not json"])
def test_provider_parser_rejects_malformed_or_truncated_output(payload):
    with pytest.raises((DiscoveryError, json.JSONDecodeError)):
        _parse_provider(payload)


@pytest.mark.parametrize("tail", ["\0", "x" * 32768])
def test_nul_or_oversized_command_line_blocks(layout, tail):
    _, _, rows = layout
    altered = (*rows[:-1], replace(rows[-1], command_line=rows[-1].command_line + tail))
    snap, _ = _discover(altered)
    assert any("invalid or truncated" in issue for issue in snap.issues)


@pytest.mark.parametrize(
    ("method", "redirected"), [("console", False), ("console", True), ("module", False), ("module", True)]
)
def test_own_launch_chain_matches_both_cpython_command_line_forms(layout, method, redirected):
    root, args, (shell, launcher, shim, worker) = layout
    tail = (LAUNCHER, *args)
    rows = (shell, launcher, shim, worker)
    if method == "module":
        tail = ("-m", "ragnatela", *args)
        shim = replace(shim, parent_process_id=1, command_line=list2cmdline((PY, *tail)))
        rows = (shell, shim, worker)
    rows = (*rows[:-1], replace(worker, command_line=list2cmdline((PY if redirected else BASE, *tail))))
    results = _verdict(root, _snapshot(rows), tail)
    assert results[4] is C.SELF_RUNNER
    assert all(results[r.process_id] is C.LAUNCHER_HELPER for r in rows[:-1])


def _external(tail=("-m", "another_app.service", "--service")):
    return (
        record(10, 1, APP, (APP, *tail), age=9),
        record(11, 10, APP_BASE, (APP, *tail), age=8),
    )


def test_external_alias_evidence_reproduces_v4_false_positive_and_resolves_in_v5(layout):
    root, args, rows = layout
    parent, worker = _external(("-m", "belial.fixture", "--synthetic"))
    v4_rows = tuple(replace(r, command_line=r.command_line.replace(R654_COMMAND, R653_COMMAND)) for r in rows)
    old = classify_conflicts_v4(
        run_id=RUN,
        state_root=root,
        processes=(*v4_rows, parent, worker),
        current_pid=4,
        runtime=RuntimeIdentity(PY, BASE, (LAUNCHER, R653_COMMAND, *args[1:])),
        now=NOW,
    )
    assert next(f for f in old if f.process_id == 11).classification is C.AMBIGUOUS_PROCESS
    findings = _verdict(root, _snapshot((*rows, parent, worker)), (LAUNCHER, *args))
    assert findings[10] is findings[11] is C.VERIFIED_NON_COLLECTOR


@pytest.mark.parametrize(
    "fault", ["later", "cycle", "missing", "session", "arguments", "venv", "image", "argv"]
)
def test_external_alias_must_be_corroborated(layout, fault):
    root, args, rows = layout
    parent, worker = _external()
    read_home = lambda path: APP_HOME
    if fault == "later":
        parent = replace(parent, creation_time=NOW)
    elif fault == "cycle":
        parent = replace(parent, parent_process_id=11, creation_time=worker.creation_time)
    elif fault == "missing":
        worker = replace(worker, parent_process_id=33)
    elif fault == "arguments":
        parent = replace(parent, command_line=parent.command_line + " --mismatch")
    elif fault == "venv":
        read_home = lambda path: r"C:\different base"
    elif fault == "image":
        worker = replace(worker, executable_path=None)
    elif fault == "argv":
        worker = replace(worker, command_line=None)
    snap = _snapshot((*rows, parent, worker))
    if fault == "session":
        snap = replace(snap, sessions={**snap.sessions, 11: 2})
    assert _verdict(root, snap, (LAUNCHER, *args), read_home=read_home)[11] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("fault", ["unreadable", "malformed", "opaque", "explicit-root"])
def test_unrelated_identity_is_not_a_name_whitelist(layout, fault):
    root, args, rows = layout
    possible = {
        "unreadable": None,
        "malformed": 'python.exe -m "unterminated',
        "opaque": list2cmdline((APP, "-c", "pass")),
        "explicit-root": list2cmdline((APP, "-m", "unrelated", "--state-ro", str(root))),
    }
    process = replace(_external()[0], command_line=possible[fault])
    assert _verdict(root, _snapshot((*rows, process)), (LAUNCHER, *args))[10] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("other_root", [False, True])
def test_alias_with_actual_collector_arguments_is_still_a_collector(layout, other_root):
    root, args, rows = layout
    scope = root / "other" if other_root else root
    tail = ("-m", "ragnatela", R654_COMMAND, "--run-id", "different-run", "--state-root", str(scope))
    parent, worker = _external(tail)
    result = _verdict(root, _snapshot((*rows, parent, worker)), (LAUNCHER, *args))
    expected = C.DIFFERENT_ROOT_COLLECTOR if other_root else C.INDEPENDENT_COLLECTOR
    assert result[10] is result[11] is expected


def test_inaccessible_powershell_remains_ambiguous(layout):
    root, args, rows = layout
    hidden = replace(rows[0], process_id=99, command_line=None)
    assert _verdict(root, _snapshot((*rows, hidden)), (LAUNCHER, *args))[99] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("released", [False, True])
def test_sqlite_owner_supersedes_noncollector_inference(layout, released):
    root, args, rows = layout
    write_ownership(root, owner_pid=11, heartbeat=NOW, ownership_state="RELEASED" if released else "ACTIVE")
    result = _verdict(root, _snapshot((*rows, *_external())), (LAUNCHER, *args))
    assert result[11] is (C.VERIFIED_NON_COLLECTOR if released else C.SAME_ROOT_ACTIVE_OWNER)


def test_discovery_then_late_contention_has_one_fenced_writer_without_duplicate_or_cursor_damage(layout):
    root, args, rows = layout
    assert _verdict(root, _snapshot(rows), (LAUNCHER, *args))[4] is C.SELF_RUNNER
    root.mkdir()
    database, lease = root / "ragnatela.sqlite3", root / "collector.lease.json"
    start, both_decided = threading.Barrier(2), threading.Barrier(2)
    verdicts = []

    def contend(index):
        owner = CollectorOwnership(database, lease, stale_seconds=120, clock=lambda: NOW, timeout=5)
        start.wait(10)
        try:
            fence = owner.acquire()
        except ActiveOwnershipError:
            verdicts.append(("blocked", index))
            both_decided.wait(10)
            return
        try:
            verdicts.append(("winner", index))
            both_decided.wait(10)
            with ObservatoryStore.open_collector(database, fence, clock=lambda: NOW) as store:
                observation = _observation(NOW)
                assert store.insert_observation(observation)
                assert not store.insert_observation(observation)
                store.set_cursor("R6_5_4_FIXTURE", "DEFAULT", str(index), NOW)
        finally:
            owner.release()

    threads = [threading.Thread(target=contend, args=(i,)) for i in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(15)
        assert not thread.is_alive()
    assert sorted(status for status, _ in verdicts) == ["blocked", "winner"]
    winner = next(index for status, index in verdicts if status == "winner")
    with ObservatoryStore.open_read_only(database) as store:
        assert store.integrity_check() == "ok"
        assert len(store.observations()) == 1
        assert store.get_cursor("R6_5_4_FIXTURE") == str(winner)


def test_v5_protocol_limits_match_v4_and_historical_receipt_is_not_reusable(tmp_path):
    old, new = (t("1" * 40, "2" * 40) for t in (R653Protocol, R654Protocol))
    assert {k for k, v in old.payload().items() if new.payload()[k] != v} == {
        "protocol",
        "conflict_probe_policy",
    }
    roots = {"run_id": RUN, "state_root": tmp_path / "state", "evidence_root": tmp_path / "evidence"}
    pending = authorization_draft(protocol=new, **roots)
    assert pending["approved_timestamp"] is None and pending["decision"] == "PENDING_OWNER_DECISION"
    with pytest.raises(AuthorizationError):
        validate_authorization(pending, protocol=new, now=NOW, **roots)
    prior = authorization_draft(protocol=old, **roots)
    prior.update(decision="AUTHORIZED", approved_timestamp=NOW.isoformat())
    with pytest.raises(AuthorizationError, match="schema"):
        validate_authorization(prior, protocol=new, now=NOW, **roots)


def test_v5_runner_requires_versioned_probe_and_persists_only_sanitized_provenance(monkeypatch, tmp_path):
    root = tmp_path / "state"
    proto = R654Protocol("1" * 40, "2" * 40)
    with pytest.raises(AuthorizationError, match="requires the versioned"):
        r6_5_1_runner._check_process_conflicts(proto, RUN, root, lambda *_: ())
    discovered = {"attempts": ("CIM:OK",), "identity_sources_by_pid": {"4": "TOOLHELP_QUERY_LIMITED+CIM"}}
    monkeypatch.setattr(r6_5_1_runner, "audit_conflicts_v5", lambda *_: ((), discovered))
    assert r6_5_1_runner._check_process_conflicts(proto, RUN, root, None) == discovered
    monkeypatch.setattr(r6_5_1_runner, "audit_conflicts_v5", lambda *_: (("AMBIGUOUS_PROCESS",), discovered))
    with pytest.raises(AuthorizationError, match="discovery"):
        r6_5_1_runner._check_process_conflicts(proto, RUN, root, None)
    assert not root.exists()


def test_v5_audit_exceptions_fail_closed_and_do_not_leak_backend_strings(tmp_path):
    def failed():
        raise PermissionError("synthetic private details")

    issues, evidence = audit_conflicts_v5(RUN, tmp_path, discovery=failed)
    assert len(issues) == 1 and "PermissionError" in issues[0] and "details" not in issues[0]
    assert not evidence


def test_cli_v5_routes_only_to_v5_entry(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(cli, "run_r6_5_4_live_ab", lambda **kw: calls.append(kw) or {"synthetic": True})
    args = [
        R654_COMMAND,
        "--run-id",
        RUN,
        "--state-root",
        str(tmp_path / "state"),
        "--evidence-root",
        str(tmp_path / "evidence"),
        "--authorization-receipt",
        str(tmp_path / "absent.json"),
        "--repository-root",
        str(tmp_path),
        "--candidate-commit",
        "1" * 40,
        "--candidate-tree",
        "2" * 40,
    ]
    assert cli.main(args) == 0 and calls[0]["run_id"] == RUN
