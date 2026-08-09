# tests/test_scheduler_loop.py
import asyncio
import datetime
from unittest.mock import patch

import pytest

from src.db import init_db
from web.backend import schedule_queries
from web.backend.scheduler_loop import scheduler_tick


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


@pytest.fixture
def sites_yaml(tmp_path):
    path = tmp_path / "sites.yaml"
    path.write_text(
        "sites:\n"
        "  - domain: due.com\n    display_name: Due\n    extra_paths: []\n    banned_terms: []\n"
        "  - domain: not-due.com\n    display_name: NotDue\n    extra_paths: []\n    banned_terms: []\n"
        "  - domain: also-due.com\n    display_name: AlsoDue\n    extra_paths: []\n    banned_terms: []\n"
    )
    return str(path)


def test_scheduler_tick_triggers_due_site_and_updates_last_run(db_path, sites_yaml):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    schedule_queries.upsert_schedule(db_path, "not-due.com", enabled=True, frequency="daily", time_of_day="23:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", return_value="fake-run-id") as mock_start:
        triggered = asyncio.run(scheduler_tick(db_path, sites_yaml, "/repo", now=now))

    assert triggered == ["due.com"]
    mock_start.assert_called_once_with(sites_path=sites_yaml, out_dir="reports", cwd="/repo", domain="due.com")

    updated = schedule_queries.get_all_enabled_schedules(db_path)
    due_row = next(s for s in updated if s["domain"] == "due.com")
    assert due_row["last_scheduled_run_at"] == "2026-08-09T10:00:00"


def test_scheduler_tick_skips_when_run_already_in_progress(db_path, sites_yaml):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", side_effect=RuntimeError("busy")):
        triggered = asyncio.run(scheduler_tick(db_path, sites_yaml, "/repo", now=now))

    assert triggered == []
    updated = schedule_queries.get_all_enabled_schedules(db_path)
    assert updated[0]["last_scheduled_run_at"] is None


def test_scheduler_tick_second_of_two_simultaneously_due_domains_retries_next_tick(db_path, sites_yaml):
    """Pins the concurrency invariant the final review verified live: when two
    domains are due in the same tick, start_run's existing single-run-at-a-time
    lock lets exactly one through; the other gets RuntimeError, is skipped, its
    last_scheduled_run_at stays NULL, and it remains due for the next tick."""
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    schedule_queries.upsert_schedule(db_path, "also-due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    calls = []

    def fake_start_run(**kwargs):
        calls.append(kwargs["domain"])
        if len(calls) > 1:
            raise RuntimeError("busy")
        return "fake-run-id"

    with patch("web.backend.scheduler_loop.runs.start_run", side_effect=fake_start_run):
        triggered = asyncio.run(scheduler_tick(db_path, sites_yaml, "/repo", now=now))

    assert len(calls) == 2
    assert len(triggered) == 1
    succeeded_domain = triggered[0]
    failed_domain = "also-due.com" if succeeded_domain == "due.com" else "due.com"

    updated = {s["domain"]: s for s in schedule_queries.get_all_enabled_schedules(db_path)}
    assert updated[succeeded_domain]["last_scheduled_run_at"] is not None
    assert updated[failed_domain]["last_scheduled_run_at"] is None


def test_scheduler_tick_skips_schedule_for_domain_removed_from_sites_config(db_path, sites_yaml):
    """Pins the orphan-domain fix: a schedule row for a domain no longer (or
    never) present in sites.yaml must not trigger a run or update its
    last_scheduled_run_at, even though it's enabled and due."""
    schedule_queries.upsert_schedule(db_path, "orphaned.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run") as mock_start:
        triggered = asyncio.run(scheduler_tick(db_path, sites_yaml, "/repo", now=now))

    assert triggered == []
    mock_start.assert_not_called()
    updated = schedule_queries.get_all_enabled_schedules(db_path)
    assert updated[0]["last_scheduled_run_at"] is None
