"""Read/write queries for per-site audit schedules, stored in audit_history.db."""
import sqlite3


def list_schedules(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        results = []
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                "SELECT enabled, frequency, time_of_day, day_of_week, last_scheduled_run_at "
                "FROM site_schedules WHERE domain = ?",
                (domain,),
            ).fetchone()
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "enabled": False,
                    "frequency": "daily",
                    "time_of_day": "02:00",
                    "day_of_week": None,
                    "last_scheduled_run_at": None,
                })
                continue
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "enabled": bool(row["enabled"]),
                "frequency": row["frequency"],
                "time_of_day": row["time_of_day"],
                "day_of_week": row["day_of_week"],
                "last_scheduled_run_at": row["last_scheduled_run_at"],
            })
        return results
    finally:
        conn.close()


def upsert_schedule(
    db_path: str,
    domain: str,
    enabled: bool,
    frequency: str,
    time_of_day: str,
    day_of_week: int | None,
) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            """INSERT INTO site_schedules (domain, enabled, frequency, time_of_day, day_of_week)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(domain) DO UPDATE SET
                 enabled = excluded.enabled,
                 frequency = excluded.frequency,
                 time_of_day = excluded.time_of_day,
                 day_of_week = excluded.day_of_week""",
            (domain, int(enabled), frequency, time_of_day, day_of_week),
        )
        conn.commit()
    finally:
        conn.close()


def get_all_enabled_schedules(db_path: str) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT domain, enabled, frequency, time_of_day, day_of_week, last_scheduled_run_at "
            "FROM site_schedules WHERE enabled = 1"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def update_last_scheduled_run(db_path: str, domain: str, timestamp: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            "UPDATE site_schedules SET last_scheduled_run_at = ? WHERE domain = ?",
            (timestamp, domain),
        )
        conn.commit()
    finally:
        conn.close()
