"""SQLite persistence for audit run history."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    run_timestamp TEXT NOT NULL,
    performance_score REAL,
    seo_score REAL NOT NULL,
    ai_readiness_score REAL NOT NULL,
    broken_link_count INTEGER NOT NULL,
    result_json TEXT NOT NULL
);
"""

SCHEDULES_SCHEMA = """
CREATE TABLE IF NOT EXISTS site_schedules (
    domain TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    frequency TEXT NOT NULL DEFAULT 'daily',
    time_of_day TEXT NOT NULL DEFAULT '02:00',
    day_of_week INTEGER,
    last_scheduled_run_at TEXT
);
"""

KEYWORD_RANKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_ranks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    position INTEGER,
    checked_at TEXT NOT NULL
);
"""

KEYWORD_GAPS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    competitor_domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    competitor_position INTEGER NOT NULL,
    checked_at TEXT NOT NULL
);
"""

BACKLINK_SNAPSHOTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS backlink_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    referring_domains INTEGER,
    total_backlinks INTEGER,
    checked_at TEXT NOT NULL
);
"""

KEYWORD_IDEAS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    search_volume INTEGER,
    competition_level TEXT,
    checked_at TEXT NOT NULL
);
"""

ADHOC_RUNS_SCHEMA = """
CREATE TABLE IF NOT EXISTS adhoc_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    url TEXT NOT NULL,
    run_timestamp TEXT NOT NULL,
    performance_score REAL,
    seo_score REAL NOT NULL,
    ai_readiness_score REAL NOT NULL,
    broken_link_count INTEGER NOT NULL,
    result_json TEXT NOT NULL
);
"""


def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(SCHEMA)
        conn.execute(SCHEDULES_SCHEMA)
        conn.execute(KEYWORD_RANKS_SCHEMA)
        conn.execute(KEYWORD_GAPS_SCHEMA)
        conn.execute(BACKLINK_SNAPSHOTS_SCHEMA)
        conn.execute(KEYWORD_IDEAS_SCHEMA)
        conn.execute(ADHOC_RUNS_SCHEMA)
        # Must run before any DML on this connection -- PRAGMA journal_mode
        # can't change mid-transaction, so it stays first if this function grows later.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
    finally:
        conn.close()


def insert_run(
    db_path: str,
    domain: str,
    run_timestamp: str,
    performance_score,
    seo_score: float,
    ai_readiness_score: float,
    broken_link_count: int,
    result_json: str,
) -> int:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        cur = conn.execute(
            """INSERT INTO audit_runs
               (domain, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (domain, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_history(db_path: str, domain: str, limit: int = 12) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count
               FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT ?""",
            (domain, limit),
        ).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in reversed(rows)]


def insert_adhoc_run(
    db_path: str,
    domain: str,
    url: str,
    run_timestamp: str,
    performance_score,
    seo_score: float,
    ai_readiness_score: float,
    broken_link_count: int,
    result_json: str,
) -> int:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        cur = conn.execute(
            """INSERT INTO adhoc_runs
               (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()
