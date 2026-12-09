from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import list2cmdline

import pytest

from ragnatela import cli, r6_5_1_runner
from ragnatela.process_conflicts import ProcessClassification as C
from ragnatela.process_conflicts import ProcessRecord, classify_conflicts
from ragnatela.process_conflicts_v4 import (
    R653_COMMAND,
    RuntimeIdentity,
    _windows_argv,
    classify_conflicts_v4,
    probe_conflicts_v4,
)
from ragnatela.r6_5_2_runner import R652Protocol
from ragnatela.r6_5_3_runner import R653Protocol, authorization_draft, validate_authorization
from ragnatela.r6_5_live_ab import AuthorizationError
from tests.test_r6_5_2_conflict_probe import write_ownership

NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)
PY = r"C:\research environment\Scripts\python.exe"
BASE = r"C:\base python\python.exe"
LAUNCHER = r"C:\research environment\Scripts\ragnatela.exe"
SHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
RUN = "R6-5-3-OFFLINE-FIXTURE"


def record(pid, parent, exe, argv, *, age):
    return ProcessRecord(
        pid,
        parent,
        NOW - timedelta(seconds=age),
        exe.rsplit("\\", 1)[-1],
        exe,
        list2cmdline(argv),
    )


@pytest.fixture
def shape(tmp_path):
    state = tmp_path / "scope with spaces"
    args = (R653_COMMAND, "--run-id", RUN, "--state-root", str(state))
    shell = record(1, 0, SHELL, (SHELL, "-NoProfile"), age=20)
    launcher = record(2, 1, LAUNCHER, (LAUNCHER, *args), age=3)
    shim = record(3, 2, PY, (PY, LAUNCHER, *args), age=2)
    worker = record(4, 3, BASE, (BASE, LAUNCHER, *args), age=1)
    return state, args, (shell, launcher, shim, worker)


def verdict(state, rows, original_args, *, executable=PY, base=BASE, pid=4):
    return {
        item.process_id: item.classification
        for item in classify_conflicts_v4(
            run_id=RUN,
            state_root=state,
            processes=rows,
            current_pid=pid,
            runtime=RuntimeIdentity(executable, base, original_args),
            now=NOW,
        )
    }


def test_v3_launcher_shape_fails_but_v4_verifies_all_links(shape):
    state, args, rows = shape
    old_args = ("r6-5-2-live-ab-run", *args[1:])
    v3 = tuple(replace(row, command_line=row.command_line.replace(R653_COMMAND, old_args[0])) for row in rows)
    old = {
        x.process_id: x.classification
        for x in classify_conflicts(
            run_id=RUN,
            state_root=state,
            processes=v3,
            current_pid=4,
            now=NOW,
        )
    }
    assert old[2] is C.INDEPENDENT_COLLECTOR
    assert old[4] is C.AMBIGUOUS_PROCESS
    assert verdict(state, rows, (LAUNCHER, *args)) == {
        1: C.LAUNCHER_HELPER,
        2: C.LAUNCHER_HELPER,
        3: C.LAUNCHER_HELPER,
        4: C.SELF_RUNNER,
    }


def test_python_314_redirected_argv0_is_bound_only_to_verified_parent(shape):
    state, args, (shell, launcher, shim, worker) = shape
    tail = (LAUNCHER, *args)
    worker = replace(worker, command_line=list2cmdline((PY, *tail)))
    other = replace(worker, process_id=30)
    result = verdict(state, (shell, launcher, shim, worker, other), tail)
    assert result[4] is C.SELF_RUNNER
    assert result[3] is C.LAUNCHER_HELPER
    assert result[30] is C.AMBIGUOUS_PROCESS
    orphan = replace(worker, parent_process_id=30)
    assert verdict(state, (shell, launcher, shim, orphan), tail)[4] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("redirected", [False, True])
def test_documented_module_supports_base_and_venv(shape, redirected):
    state, args, (shell, *_) = shape
    tail = ("-X", "dev", "-m", "ragnatela", *args)
    rows = (shell, record(3, 1, PY, (PY, *tail), age=2)) if redirected else (shell,)
    rows += (record(4, 3 if redirected else 1, BASE, (BASE, *tail), age=1),)
    out = verdict(state, rows, tail, executable=PY if redirected else BASE)
    assert out[4] is C.SELF_RUNNER
    assert out[1] is C.LAUNCHER_HELPER
    assert (out.get(3) is C.LAUNCHER_HELPER) is redirected


@pytest.mark.parametrize(
    "changed", ["root", "run", "image", "raw_argv", "unreadable", "short_root", "duplicate"]
)
def test_current_pid_is_never_exempt_without_unique_binding(shape, changed):
    state, args, (*parents, worker) = shape
    tail = (LAUNCHER, *args)
    updates = {
        "root": {"command_line": list2cmdline((BASE, *tail[:-1], str(state / "other")))},
        "run": {"command_line": worker.command_line.replace(RUN, "other-run")},
        "image": {"executable_path": r"C:\other python\python.exe"},
        "raw_argv": {"command_line": worker.command_line + " --resume"},
        "unreadable": {"command_line": None},
        "short_root": {"command_line": worker.command_line.replace("--state-root", "--state-ro")},
        "duplicate": {"command_line": worker.command_line + f' --state-root "{state}"'},
    }
    assert verdict(state, (*parents, replace(worker, **updates[changed])), tail)[4] is C.AMBIGUOUS_PROCESS


@pytest.mark.parametrize("which", [0, 1, 2])
def test_reused_parent_pid_with_impossible_start_never_earns_helper(shape, which):
    state, args, original = shape
    rows = list(original)
    rows[which] = replace(rows[which], creation_time=NOW)
    result = verdict(state, rows, (LAUNCHER, *args))
    assert result[4] is C.AMBIGUOUS_PROCESS
    assert C.LAUNCHER_HELPER not in result.values()


def test_missing_cyclic_and_duplicate_parent_records_block(shape):
    state, args, (shell, launcher, shim, worker) = shape
    tail = (LAUNCHER, *args)
    for rows in (
        (shell, launcher, worker),
        (shell, launcher, replace(shim, parent_process_id=4), worker),
        (shell, launcher, shim, shim, worker),
        (shell, launcher, shim),
    ):
        assert C.AMBIGUOUS_PROCESS in verdict(state, rows, tail).values()


def test_mismatched_launcher_or_redirector_is_not_a_helper(shape):
    state, args, (shell, launcher, shim, worker) = shape
    tail = (LAUNCHER, *args)
    for rows in (
        (shell, launcher, shim, replace(worker, parent_process_id=2)),
        (shell, launcher, replace(shim, command_line=shim.command_line + " --resume"), worker),
        (shell, replace(launcher, command_line=launcher.command_line + " --resume"), shim, worker),
        (shell, replace(launcher, executable_path=r"C:\alternate\ragnatela.exe"), shim, worker),
    ):
        assert verdict(state, rows, tail)[4] is C.AMBIGUOUS_PROCESS


def test_same_root_descendant_and_independent_collector_still_block(shape):
    state, args, rows = shape
    same = (BASE, "-m", "ragnatela", *args)
    descendant = record(15, 4, BASE, same, age=0)
    independent = record(16, 25, BASE, same, age=2)
    other = record(17, 25, BASE, (*same[:-1], str(state / "other")), age=2)
    verdicts = verdict(state, (*rows, descendant, independent, other), (LAUNCHER, *args))
    assert verdicts[15] is verdicts[16] is C.INDEPENDENT_COLLECTOR
    assert verdicts[17] is C.DIFFERENT_ROOT_COLLECTOR


@pytest.mark.parametrize("missing", ["command_line", "executable_path", "creation_time"])
def test_unrelated_unreadable_powershell_is_never_a_helper(shape, missing):
    state, args, rows = shape
    outside = replace(record(19, 20, SHELL, (SHELL, "-NoProfile"), age=3), **{missing: None})
    classes = verdict(state, (*rows, outside), (LAUNCHER, *args))
    assert classes[19] is C.AMBIGUOUS_PROCESS
    assert classes[4] is C.SELF_RUNNER


def test_powershell_exception_requires_immediate_exact_launcher(shape):
    state, args, (shell, launcher, shim, worker) = shape
    shell = replace(shell, command_line=f'"{SHELL}" -Command & {list2cmdline((LAUNCHER, *args))}')
    # The Windows launch path in the PowerShell parser can contain spaces.
    result = verdict(state, (shell, launcher, shim, worker), (LAUNCHER, *args))
    assert result[1] is C.LAUNCHER_HELPER
    outside = replace(shell, process_id=22)
    assert verdict(state, (outside, shell, launcher, shim, worker), (LAUNCHER, *args))[22] is (
        C.INDEPENDENT_COLLECTOR
    )


@pytest.mark.parametrize("expired", [False, True])
def test_sqlite_active_generation_precedes_exemptions_and_pid_reuse_stays_stale(shape, expired):
    state, args, rows = shape
    state.mkdir()
    write_ownership(state, owner_pid=50, heartbeat=NOW - timedelta(seconds=121 if expired else 1))
    if not expired:
        assert verdict(state, rows, (LAUNCHER, *args))[50] is C.SAME_ROOT_ACTIVE_OWNER
        return
    reused = record(50, 1, BASE, (BASE, "unrelated.py"), age=1)
    items = classify_conflicts_v4(
        run_id=RUN,
        state_root=state,
        processes=(*rows, reused),
        current_pid=4,
        runtime=RuntimeIdentity(PY, BASE, (LAUNCHER, *args)),
        now=NOW,
    )
    assert any(i.classification is C.STALE_PROCESS_RECORD and "PID was reused" in i.reason for i in items)


def test_discovery_error_blocks():
    def denied():
        raise PermissionError

    issues = probe_conflicts_v4(RUN, Path.cwd(), discovery=denied)
    assert len(issues) == 1
    assert "AMBIGUOUS_PROCESS" in issues[0] and "PermissionError" in issues[0]


def test_windows_argv_round_trip():
    tokens = (PY, "-m", "ragnatela", "", 'embedded"quote', "with spaces\\", r"C:\normal")
    assert _windows_argv(list2cmdline(tokens)) == tokens
    with pytest.raises(ValueError, match="unterminated"):
        _windows_argv('python.exe "unterminated')


def test_new_protocol_preserves_every_frozen_workload_field_and_rejects_pending_and_v3(tmp_path):
    old = R652Protocol("1" * 40, "2" * 40)
    new = R653Protocol("1" * 40, "2" * 40)
    v3_payload, v4_payload = old.payload(), new.payload()
    assert {k for k in v3_payload if v3_payload[k] != v4_payload[k]} == {"protocol", "conflict_probe_policy"}
    assert old.fingerprint != new.fingerprint
    params = {"run_id": RUN, "state_root": tmp_path / "state", "evidence_root": tmp_path / "evidence"}
    pending = authorization_draft(protocol=new, **params)
    assert pending["approved_timestamp"] is None and pending["decision"] == "PENDING_OWNER_DECISION"
    with pytest.raises(AuthorizationError):
        validate_authorization(pending, protocol=new, now=NOW, **params)
    legacy = authorization_draft(protocol=old, **params)
    legacy.update(decision="AUTHORIZED", approved_timestamp=NOW.isoformat())
    with pytest.raises(AuthorizationError, match="schema"):
        validate_authorization(legacy, protocol=new, now=NOW, **params)


def test_v4_preflight_selects_v4_probe_and_fails_before_root_creation(monkeypatch, tmp_path):
    selected = []
    monkeypatch.setattr(
        r6_5_1_runner,
        "probe_conflicts_v4",
        lambda run, state: (selected.append((run, state)) or "AMBIGUOUS_PROCESS:synthetic",),
    )
    protocol = R653Protocol("1" * 40, "2" * 40)
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    params = {"run_id": RUN, "state_root": state, "evidence_root": evidence}
    synthetic = authorization_draft(protocol=protocol, **params)
    synthetic.update(decision="AUTHORIZED", approved_timestamp=NOW.isoformat())
    with pytest.raises(AuthorizationError, match="AMBIGUOUS_PROCESS"):
        r6_5_1_runner.preflight(
            receipt=synthetic,
            protocol=protocol,
            repository_root=tmp_path,
            now=NOW,
            clock_probe=lambda: r6_5_1_runner.ClockEvidence(True, 0.0, "synthetic"),
            candidate_verifier=lambda *_: None,
            **params,
        )
    assert selected == [(RUN, state)] and not state.exists() and not evidence.exists()


def test_cli_selects_v4_without_calling_a_real_runner(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(cli, "run_r6_5_3_live_ab", lambda **kwargs: calls.append(kwargs) or {"offline": True})
    assert (
        cli.main(
            [
                R653_COMMAND,
                "--run-id",
                RUN,
                "--state-root",
                str(tmp_path / "state"),
                "--evidence-root",
                str(tmp_path / "evidence"),
                "--authorization-receipt",
                str(tmp_path / "never.json"),
                "--repository-root",
                str(tmp_path),
                "--candidate-commit",
                "1" * 40,
                "--candidate-tree",
                "2" * 40,
            ]
        )
        == 0
    )
    assert calls[0]["run_id"] == RUN and calls[0]["resume"] is False
