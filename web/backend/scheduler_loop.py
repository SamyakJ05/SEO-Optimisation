"""Background loop: periodically checks per-site schedules and triggers due runs."""
import asyncio
import datetime
import logging

from src.scheduler import is_schedule_due
from web.backend import runs, schedule_queries, sites_config

logger = logging.getLogger(__name__)


async def scheduler_tick(db_path: str, sites_path: str, repo_root: str, now: datetime.datetime | None = None) -> list[str]:
    """Runs one check-and-trigger pass. Returns the list of domains it started a run for."""
    if now is None:
        now = datetime.datetime.now()

    configured_domains = {site["domain"] for site in sites_config.load_sites_config(sites_path)}

    triggered = []
    for schedule in schedule_queries.get_all_enabled_schedules(db_path):
        if schedule["domain"] not in configured_domains:
            logger.info("Skipping schedule for %s -- domain no longer in %s", schedule["domain"], sites_path)
            continue
        if not is_schedule_due(schedule, now):
            continue
        try:
            runs.start_run(sites_path=sites_path, out_dir="reports", cwd=repo_root, domain=schedule["domain"])
        except RuntimeError:
            logger.info("Skipping scheduled run for %s -- another run is already in progress", schedule["domain"])
            continue
        schedule_queries.update_last_scheduled_run(db_path, schedule["domain"], now.isoformat(timespec="seconds"))
        triggered.append(schedule["domain"])
    return triggered


async def scheduler_loop(db_path: str, sites_path: str, repo_root: str, interval_seconds: int = 60) -> None:
    while True:
        try:
            await scheduler_tick(db_path, sites_path, repo_root)
        except Exception:
            logger.exception("Scheduler tick failed")
        await asyncio.sleep(interval_seconds)
