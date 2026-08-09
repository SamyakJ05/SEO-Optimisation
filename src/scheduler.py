"""Pure scheduling logic: decide whether a per-site schedule is due to run right now."""
import datetime


def is_schedule_due(schedule: dict, now: datetime.datetime) -> bool:
    if not schedule["enabled"]:
        return False

    hour, minute = map(int, schedule["time_of_day"].split(":"))
    scheduled_today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    last_run = schedule.get("last_scheduled_run_at")
    if isinstance(last_run, str):
        last_run = datetime.datetime.fromisoformat(last_run)

    if schedule["frequency"] == "daily":
        if now < scheduled_today:
            return False
        if last_run is not None and last_run.date() == now.date():
            return False
        return True

    if schedule["frequency"] == "weekly":
        if now.weekday() != schedule["day_of_week"]:
            return False
        if now < scheduled_today:
            return False
        if last_run is not None and (now.date() - last_run.date()).days < 7:
            return False
        return True

    return False
