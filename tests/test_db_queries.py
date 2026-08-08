import json
import sqlite3

import pytest

from web.backend.db_queries import list_sites_with_latest_scores, get_site_detail

SCHEMA = """
CREATE TABLE audit_runs (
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


@pytest.fixture
def seeded_db(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None,
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("audited.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 2, json.dumps(result)),
    )
    conn.commit()
    conn.close()
    return db_path


def test_list_sites_with_latest_scores_includes_unaudited_sites(seeded_db):
    sites_config = [
        {"domain": "audited.com", "display_name": "Audited Co"},
        {"domain": "unaudited.com", "display_name": "Unaudited Co"},
    ]

    result = list_sites_with_latest_scores(seeded_db, sites_config)

    assert len(result) == 2
    audited = next(r for r in result if r["domain"] == "audited.com")
    assert audited["display_name"] == "Audited Co"
    assert audited["run_timestamp"] == "2026-08-09T00:00:00"
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0}
    assert audited["broken_link_count"] == 2

    unaudited = next(r for r in result if r["domain"] == "unaudited.com")
    assert unaudited["run_timestamp"] is None
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None}
    assert unaudited["broken_link_count"] is None


def test_get_site_detail_returns_none_for_unknown_domain(seeded_db):
    assert get_site_detail(seeded_db, "nonexistent.com") is None


def test_get_site_detail_returns_report_and_history(seeded_db):
    detail = get_site_detail(seeded_db, "audited.com")

    assert detail["domain"] == "audited.com"
    assert detail["run_timestamp"] == "2026-08-09T00:00:00"
    assert detail["report"]["seo"] == 90.0
    assert detail["report"]["ai_readiness"] == 100.0
    assert len(detail["history"]) == 1
    assert detail["history"][0]["seo_score"] == 90.0
