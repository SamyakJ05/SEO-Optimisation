import json
import sqlite3

import pytest

from web.backend.db_queries import list_sites_with_latest_scores, get_site_detail, list_all_issues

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
    # seeded_db's stored result_json predates the "schema" field (a realistic
    # scenario for any row persisted before this feature shipped) -- confirms
    # parsed.get("schema") degrades gracefully to None rather than KeyError.
    # seeded_db's stored result_json predates the "overall" field too -- confirms
    # parsed.get("overall") degrades gracefully to None, same as "schema" already does.
    assert audited["scores"] == {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": None, "overall": None}
    assert audited["broken_link_count"] == 2

    unaudited = next(r for r in result if r["domain"] == "unaudited.com")
    assert unaudited["run_timestamp"] is None
    assert unaudited["scores"] == {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None, "overall": None}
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


@pytest.fixture
def seeded_db_with_issues(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 60.0, "ai_readiness": 40.0, "ui_ux": 80.0, "policy": 80.0,
        "seo_data": {},
        "broken_links": [{"url": "https://audited.com/dead", "status": 404, "broken": True, "error": None}],
        "ai_result": {"js_shell": {"is_js_shell": True, "ratio": 0.05}},
        "policy_matches": [{"term": "BadBrand", "index": 5, "context": "...BadBrand..."}],
        "perf_result": None, "gsc_result": None,
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("flagged.com", "2026-08-09T00:00:00", None, 60.0, 40.0, 1, json.dumps(result)),
    )
    conn.commit()
    conn.close()
    return db_path


def test_list_all_issues_flattens_broken_links_policy_and_js_shell(seeded_db_with_issues):
    sites_config = [{"domain": "flagged.com", "display_name": "Flagged Co"}]

    issues = list_all_issues(seeded_db_with_issues, sites_config)

    types = {i["type"] for i in issues}
    assert types == {"broken_link", "policy_violation", "js_shell"}
    broken = next(i for i in issues if i["type"] == "broken_link")
    assert broken["domain"] == "flagged.com"
    assert "dead" in broken["detail"]
    policy = next(i for i in issues if i["type"] == "policy_violation")
    assert policy["severity"] == "critical"
    js_shell = next(i for i in issues if i["type"] == "js_shell")
    assert "5.0%" in js_shell["detail"]


def test_list_all_issues_skips_unaudited_sites(tmp_path):
    db_path = str(tmp_path / "empty.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    conn.commit()
    conn.close()

    issues = list_all_issues(db_path, [{"domain": "never-run.com", "display_name": "Never Run"}])

    assert issues == []


def test_list_sites_with_latest_scores_uses_connect_timeout(seeded_db, monkeypatch):
    import web.backend.db_queries as db_queries_module

    real_connect = db_queries_module.sqlite3.connect
    calls = []

    def spy_connect(*args, **kwargs):
        calls.append(kwargs)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(db_queries_module.sqlite3, "connect", spy_connect)

    list_sites_with_latest_scores(seeded_db, [{"domain": "audited.com", "display_name": "Audited Co"}])

    assert calls[0].get("timeout") == 10


ADHOC_SCHEMA = """
CREATE TABLE adhoc_runs (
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


@pytest.fixture
def adhoc_db(tmp_path):
    db_path = str(tmp_path / "adhoc_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(ADHOC_SCHEMA)
    conn.commit()
    conn.close()
    return db_path


def test_list_adhoc_history_empty(adhoc_db):
    from web.backend.db_queries import list_adhoc_history
    assert list_adhoc_history(adhoc_db) == []


def test_list_adhoc_history_returns_newest_first_with_parsed_report(adhoc_db):
    from web.backend.db_queries import list_adhoc_history
    conn = sqlite3.connect(adhoc_db)
    result = {"performance": None, "seo": 80.0, "ai_readiness": 90.0, "ui_ux": 70.0, "policy": 100.0}
    conn.execute(
        "INSERT INTO adhoc_runs (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("old.com", "https://old.com", "2026-08-01T00:00:00", None, 80.0, 90.0, 0, json.dumps(result)),
    )
    conn.execute(
        "INSERT INTO adhoc_runs (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("new.com", "https://new.com", "2026-08-09T00:00:00", None, 80.0, 90.0, 0, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    history = list_adhoc_history(adhoc_db)

    assert len(history) == 2
    assert history[0]["domain"] == "new.com"
    assert history[1]["domain"] == "old.com"
    assert history[0]["report"]["seo"] == 80.0


def test_list_adhoc_history_respects_limit(adhoc_db):
    from web.backend.db_queries import list_adhoc_history
    conn = sqlite3.connect(adhoc_db)
    result = {"performance": None, "seo": 80.0, "ai_readiness": 90.0, "ui_ux": 70.0, "policy": 100.0}
    for i in range(5):
        conn.execute(
            "INSERT INTO adhoc_runs (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (f"site{i}.com", f"https://site{i}.com", f"2026-08-0{i+1}T00:00:00", None, 80.0, 90.0, 0, json.dumps(result)),
        )
    conn.commit()
    conn.close()

    history = list_adhoc_history(adhoc_db, limit=3)

    assert len(history) == 3


def test_list_sites_with_latest_scores_includes_schema_when_present(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 85.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None, "schema_result": {"entities": []},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("audited.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 2, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    results = list_sites_with_latest_scores(db_path, [{"domain": "audited.com", "display_name": "Audited Co"}])

    assert results[0]["scores"]["schema"] == 85.0


def test_list_sites_with_latest_scores_includes_overall_when_present(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 85.0, "overall": 92.5,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None, "schema_result": {"entities": []},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("audited.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 2, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    results = list_sites_with_latest_scores(db_path, [{"domain": "audited.com", "display_name": "Audited Co"}])

    assert results[0]["scores"]["overall"] == 92.5


def test_list_all_issues_includes_schema_missing_required(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 70.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": [
            {"type": "Article", "recognized": True, "missing_required": ["datePublished"], "missing_recommended": []},
            {"type": "WebSite", "recognized": True, "missing_required": [], "missing_recommended": ["potentialAction"]},
        ]},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("flagged.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 0, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    issues = list_all_issues(db_path, [{"domain": "flagged.com", "display_name": "Flagged Co"}])

    schema_issues = [i for i in issues if i["type"] == "schema_missing_required"]
    assert len(schema_issues) == 1
    assert schema_issues[0]["severity"] == "important"
    assert "Article" in schema_issues[0]["detail"]
    assert "datePublished" in schema_issues[0]["detail"]


def test_list_all_issues_handles_entity_missing_the_missing_required_key_entirely(tmp_path):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0, "schema": 90.0,
        "seo_data": {}, "broken_links": [], "ai_result": {}, "policy_matches": [],
        "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": [
            {"type": "SomeUnknownType", "recognized": False},
        ]},
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("flagged.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 0, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    # Must not raise even though this entity dict has no "missing_required" key at all.
    issues = list_all_issues(db_path, [{"domain": "flagged.com", "display_name": "Flagged Co"}])

    assert not any(i["type"] == "schema_missing_required" for i in issues)
