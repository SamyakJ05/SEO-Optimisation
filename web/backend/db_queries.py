"""Read-only queries against audit_history.db for the web API."""
import json
import sqlite3


def list_sites_with_latest_scores(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        results = []
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score,
                          broken_link_count, result_json
                   FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT 1""",
                (domain,),
            ).fetchone()
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "run_timestamp": None,
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None},
                    "broken_link_count": None,
                })
                continue
            parsed = json.loads(row["result_json"])
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "run_timestamp": row["run_timestamp"],
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                },
                "broken_link_count": row["broken_link_count"],
            })
        return results
    finally:
        conn.close()


def get_site_detail(db_path: str, domain: str, history_limit: int = 50) -> dict | None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        latest = conn.execute(
            """SELECT run_timestamp, result_json FROM audit_runs
               WHERE domain = ? ORDER BY run_timestamp DESC LIMIT 1""",
            (domain,),
        ).fetchone()
        if latest is None:
            return None
        parsed = json.loads(latest["result_json"])
        history_rows = conn.execute(
            """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count
               FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT ?""",
            (domain, history_limit),
        ).fetchall()
        history = [dict(r) for r in reversed(history_rows)]
        return {
            "domain": domain,
            "run_timestamp": latest["run_timestamp"],
            "report": parsed,
            "history": history,
        }
    finally:
        conn.close()
