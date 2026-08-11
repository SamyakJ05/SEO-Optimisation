"""Persistence + latest-snapshot reads for Flow B (DataForSEO) competitive data.
Each persist_* call writes one append-only run's worth of rows, all stamped with
the same checked_at -- get_latest_snapshot groups by that timestamp to return
exactly one run's results per data type, not a flattened mix of runs."""
import sqlite3


def persist_rank_tracking(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_ranks (domain, keyword, position, checked_at) VALUES (?, ?, ?, ?)",
            [(domain, r["keyword"], r["position"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()


def persist_keyword_gap(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_gaps (domain, competitor_domain, keyword, competitor_position, checked_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [(domain, r["competitor_domain"], r["keyword"], r["competitor_position"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()


def persist_keyword_ideas(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_ideas (domain, keyword, search_volume, competition_level, checked_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [(domain, r["keyword"], r["search_volume"], r["competition_level"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()


def persist_backlinks_summary(db_path: str, domain: str, summary: dict, checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            "INSERT INTO backlink_snapshots (domain, referring_domains, total_backlinks, checked_at) "
            "VALUES (?, ?, ?, ?)",
            (domain, summary.get("referring_domains"), summary.get("total_backlinks"), checked_at),
        )
        conn.commit()
    finally:
        conn.close()


def get_latest_snapshot(db_path: str, domain: str) -> dict:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        latest_rank_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_ranks WHERE domain = ?", (domain,)
        ).fetchone()[0]
        rank_tracking = None
        if latest_rank_check is not None:
            rows = conn.execute(
                "SELECT keyword, position FROM keyword_ranks WHERE domain = ? AND checked_at = ?",
                (domain, latest_rank_check),
            ).fetchall()
            rank_tracking = [dict(row) for row in rows]

        latest_gap_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_gaps WHERE domain = ?", (domain,)
        ).fetchone()[0]
        keyword_gap = None
        if latest_gap_check is not None:
            rows = conn.execute(
                "SELECT competitor_domain, keyword, competitor_position FROM keyword_gaps "
                "WHERE domain = ? AND checked_at = ?",
                (domain, latest_gap_check),
            ).fetchall()
            keyword_gap = [dict(row) for row in rows]

        latest_ideas_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_ideas WHERE domain = ?", (domain,)
        ).fetchone()[0]
        keyword_ideas = None
        if latest_ideas_check is not None:
            rows = conn.execute(
                "SELECT keyword, search_volume, competition_level FROM keyword_ideas "
                "WHERE domain = ? AND checked_at = ?",
                (domain, latest_ideas_check),
            ).fetchall()
            keyword_ideas = [dict(row) for row in rows]

        backlinks_row = conn.execute(
            "SELECT referring_domains, total_backlinks, checked_at FROM backlink_snapshots "
            "WHERE domain = ? ORDER BY checked_at DESC LIMIT 1",
            (domain,),
        ).fetchone()
        backlinks = dict(backlinks_row) if backlinks_row else None

        timestamps = [
            t for t in (latest_rank_check, latest_gap_check, latest_ideas_check, backlinks["checked_at"] if backlinks else None)
            if t is not None
        ]
        last_checked_at = max(timestamps) if timestamps else None

        return {
            "rank_tracking": rank_tracking,
            "keyword_gap": keyword_gap,
            "keyword_ideas": keyword_ideas,
            "backlinks": backlinks,
            "last_checked_at": last_checked_at,
        }
    finally:
        conn.close()
