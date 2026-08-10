"""Read-only queries against audit_history.db for the web API."""
import json
import sqlite3


def list_sites_with_latest_scores(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        results = []
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score,
                          broken_link_count, result_json
                   FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC, id DESC LIMIT 1""",
                (domain,),
            ).fetchone()
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "run_timestamp": None,
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None, "overall": None},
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
                    "schema": parsed.get("schema"),
                    "overall": parsed.get("overall"),
                },
                "broken_link_count": row["broken_link_count"],
            })
        return results
    finally:
        conn.close()


def get_site_detail(db_path: str, domain: str, history_limit: int = 50) -> dict | None:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        latest = conn.execute(
            """SELECT run_timestamp, result_json FROM audit_runs
               WHERE domain = ? ORDER BY run_timestamp DESC, id DESC LIMIT 1""",
            (domain,),
        ).fetchone()
        if latest is None:
            return None
        parsed = json.loads(latest["result_json"])
        history_rows = conn.execute(
            """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count
               FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC, id DESC LIMIT ?""",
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


def list_all_issues(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    issues = []
    try:
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                """SELECT result_json FROM audit_runs
                   WHERE domain = ? ORDER BY run_timestamp DESC, id DESC LIMIT 1""",
                (domain,),
            ).fetchone()
            if row is None:
                continue
            parsed = json.loads(row["result_json"])
            for link in parsed.get("broken_links", []):
                issues.append({
                    "domain": domain,
                    "type": "broken_link",
                    "severity": "important",
                    "detail": f"{link.get('url')} ({link.get('status') or link.get('error')})",
                })
            for match in parsed.get("policy_matches", []):
                issues.append({
                    "domain": domain,
                    "type": "policy_violation",
                    "severity": "critical",
                    "detail": f'banned term "{match.get("term")}": {match.get("context")}',
                })
            js_shell = parsed.get("ai_result", {}).get("js_shell", {})
            if js_shell.get("is_js_shell"):
                ratio = js_shell.get("ratio", 0)
                issues.append({
                    "domain": domain,
                    "type": "js_shell",
                    "severity": "important",
                    "detail": f"page is a JS shell (raw/rendered ratio {ratio * 100:.1f}%)",
                })
            for finding in parsed.get("schema_result", {}).get("entities", []):
                if finding.get("missing_required"):
                    missing = finding["missing_required"]
                    plural = "y" if len(missing) == 1 else "ies"
                    issues.append({
                        "domain": domain,
                        "type": "schema_missing_required",
                        "severity": "important",
                        "detail": f"{finding.get('type')} missing required propert{plural}: {', '.join(missing)}",
                    })
        return issues
    finally:
        conn.close()


def list_adhoc_history(db_path: str, limit: int = 20) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT id, domain, url, run_timestamp, result_json FROM adhoc_runs
               ORDER BY run_timestamp DESC, id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "domain": row["domain"],
                "url": row["url"],
                "run_timestamp": row["run_timestamp"],
                "report": json.loads(row["result_json"]),
            }
            for row in rows
        ]
    finally:
        conn.close()
