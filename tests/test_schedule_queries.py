import pytest

from src.db import init_db
from web.backend.schedule_queries import (
    get_all_enabled_schedules,
    list_schedules,
    update_last_scheduled_run,
    upsert_schedule,
)


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


def test_list_schedules_defaults_for_site_with_no_row(db_path):
    sites_config = [{"domain": "example.com", "display_name": "Example"}]

    schedules = list_schedules(db_path, sites_config)

    assert len(schedules) == 1
    assert schedules[0]["domain"] == "example.com"
    assert schedules[0]["enabled"] is False
    assert schedules[0]["frequency"] == "daily"
    assert schedules[0]["time_of_day"] == "02:00"
    assert schedules[0]["last_scheduled_run_at"] is None


def test_upsert_schedule_then_list_reflects_it(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="weekly", time_of_day="09:30", day_of_week=2)

    schedules = list_schedules(db_path, [{"domain": "example.com", "display_name": "Example"}])

    assert schedules[0]["enabled"] is True
    assert schedules[0]["frequency"] == "weekly"
    assert schedules[0]["time_of_day"] == "09:30"
    assert schedules[0]["day_of_week"] == 2


def test_upsert_schedule_twice_updates_existing_row(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)
    upsert_schedule(db_path, "example.com", enabled=False, frequency="daily", time_of_day="02:00", day_of_week=None)

    schedules = list_schedules(db_path, [{"domain": "example.com", "display_name": "Example"}])

    assert len(schedules) == 1
    assert schedules[0]["enabled"] is False


def test_get_all_enabled_schedules_excludes_disabled(db_path):
    upsert_schedule(db_path, "enabled-site.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)
    upsert_schedule(db_path, "disabled-site.com", enabled=False, frequency="daily", time_of_day="02:00", day_of_week=None)

    enabled = get_all_enabled_schedules(db_path)

    domains = [s["domain"] for s in enabled]
    assert "enabled-site.com" in domains
    assert "disabled-site.com" not in domains


def test_update_last_scheduled_run_persists(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)

    update_last_scheduled_run(db_path, "example.com", "2026-08-09T14:00:00")

    enabled = get_all_enabled_schedules(db_path)
    assert enabled[0]["last_scheduled_run_at"] == "2026-08-09T14:00:00"
