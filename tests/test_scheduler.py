# tests/test_scheduler.py
import datetime

from src.scheduler import is_schedule_due


def test_daily_not_due_before_scheduled_time():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 13, 59)
    assert is_schedule_due(schedule, now) is False


def test_daily_due_at_scheduled_time():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 14, 0)
    assert is_schedule_due(schedule, now) is True


def test_daily_due_after_scheduled_time_same_day_if_never_run():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 18, 0)
    assert is_schedule_due(schedule, now) is True


def test_daily_not_due_again_same_day_after_already_run():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": "2026-08-09T14:05:00"}
    now = datetime.datetime(2026, 8, 9, 18, 0)
    assert is_schedule_due(schedule, now) is False


def test_daily_due_again_next_day():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": "2026-08-09T14:05:00"}
    now = datetime.datetime(2026, 8, 10, 14, 1)
    assert is_schedule_due(schedule, now) is True


def test_disabled_schedule_never_due():
    schedule = {"enabled": False, "frequency": "daily", "time_of_day": "00:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 23, 59)
    assert is_schedule_due(schedule, now) is False


def test_weekly_not_due_on_wrong_day():
    # day_of_week=0 is Monday; 2026-08-09 is a Sunday (weekday()==6)
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 10, 0)
    assert is_schedule_due(schedule, now) is False


def test_weekly_due_on_correct_day_and_time():
    # 2026-08-10 is a Monday (weekday()==0)
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 10, 9, 30)
    assert is_schedule_due(schedule, now) is True


def test_weekly_not_due_again_within_same_week():
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": "2026-08-10T09:05:00"}
    now = datetime.datetime(2026, 8, 10, 12, 0)
    assert is_schedule_due(schedule, now) is False


def test_weekly_due_again_after_7_days():
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": "2026-08-10T09:05:00"}
    now = datetime.datetime(2026, 8, 17, 9, 30)  # next Monday
    assert is_schedule_due(schedule, now) is True
