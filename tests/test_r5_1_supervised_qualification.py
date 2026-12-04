from __future__ import annotations

import pytest

from ragnatela.supervised_qualification import (
    EXPECTED_PROVIDERS,
    SupervisedSchedule,
    _cursor_continuity,
    qualification_pass,
)


def test_r5_1_schedule_is_fixed_and_ordered() -> None:
    SupervisedSchedule().validate()
    with pytest.raises(ValueError, match="14,400"):
        SupervisedSchedule(duration_seconds=60).validate()
    with pytest.raises(ValueError, match="ordered"):
        SupervisedSchedule(network_failure_at=8_000, process_crash_at=7_200).validate()


def test_r5_1_pass_requires_every_independent_gate() -> None:
    summary = {
        "actual_elapsed_seconds": 14_400,
        "configured_provider_ids": list(EXPECTED_PROVIDERS),
        "sqlite_integrity": "ok",
        "network_recovery": {"pass": True},
        "process_recovery": {"pass": True},
        "backup_restore": {"pass": True},
        "api_failures": 0,
        "dashboard_failures": 0,
        "unexpected_provider_failures": 0,
        "estimated_expenditure_usd": "0",
        "source_request_coverage_pass": True,
        "metal_observation_coverage_pass": True,
    }
    assert qualification_pass(summary)
    for field in ("api_failures", "dashboard_failures", "unexpected_provider_failures"):
        failed = dict(summary)
        failed[field] = 1
        assert not qualification_pass(failed)


def test_r5_1_pass_rejects_short_or_incomplete_provider_run() -> None:
    summary = {
        "actual_elapsed_seconds": 14_399.99,
        "configured_provider_ids": list(EXPECTED_PROVIDERS),
        "sqlite_integrity": "ok",
        "network_recovery": {"pass": True},
        "process_recovery": {"pass": True},
        "backup_restore": {"pass": True},
        "api_failures": 0,
        "dashboard_failures": 0,
        "unexpected_provider_failures": 0,
        "estimated_expenditure_usd": "0",
        "source_request_coverage_pass": True,
        "metal_observation_coverage_pass": True,
    }
    assert not qualification_pass(summary)
    summary["actual_elapsed_seconds"] = 14_400
    summary["configured_provider_ids"] = ["OANDA_PRACTICE_CANDLES"]
    assert not qualification_pass(summary)


def test_cursor_continuity_allows_checkpoint_advance_but_rejects_regression() -> None:
    key = ("OANDA_PRACTICE_CANDLES", "DEFAULT")
    before = {key: ('{"latest":{"XAU_USD":{"2026-12-04T16:00:00Z":"a"}}}',
                    "2026-12-04T16:00:01Z")}
    unchanged = {key: (before[key][0], "2026-12-04T16:01:01Z")}
    advanced = {key: ('{"latest":{"XAU_USD":{"2026-12-04T16:05:00Z":"b"}}}',
                      "2026-12-04T16:05:01Z")}
    regressed = {key: ('{"latest":{"XAU_USD":{"2026-12-04T15:55:00Z":"c"}}}',
                       "2026-12-04T16:05:01Z")}
    assert _cursor_continuity(before, unchanged)
    assert _cursor_continuity(before, advanced)
    assert not _cursor_continuity(before, regressed)
    assert not _cursor_continuity(before, {})
