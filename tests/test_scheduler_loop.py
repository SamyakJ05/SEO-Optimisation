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


def test_scheduler_tick_triggers_due_site_and_updates_last_run(db_path):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    schedule_queries.upsert_schedule(db_path, "not-due.com", enabled=True, frequency="daily", time_of_day="23:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", return_value="fake-run-id") as mock_start:
        triggered = asyncio.run(scheduler_tick(db_path, "config/sites.yaml", "/repo", now=now))

    assert triggered == ["due.com"]
    mock_start.assert_called_once_with(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo", domain="due.com")

    updated = schedule_queries.get_all_enabled_schedules(db_path)
    due_row = next(s for s in updated if s["domain"] == "due.com")
    assert due_row["last_scheduled_run_at"] == "2026-08-09T10:00:00"


def test_scheduler_tick_skips_when_run_already_in_progress(db_path):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", side_effect=RuntimeError("busy")):
        triggered = asyncio.run(scheduler_tick(db_path, "config/sites.yaml", "/repo", now=now))

    assert triggered == []
    updated = schedule_queries.get_all_enabled_schedules(db_path)
    assert updated[0]["last_scheduled_run_at"] is None
