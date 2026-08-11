# tests/test_main_api.py
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.db import init_db
from web.backend import main as main_module
from web.backend.main import app

client = TestClient(app)


@pytest.fixture
def temp_env(tmp_path, monkeypatch):
    db_path = str(tmp_path / "audit_history.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    result = {
        "performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 95.0, "policy": 100.0,
        "seo_data": {}, "broken_links": [], "ai_result": {"js_shell": {"is_js_shell": False}},
        "policy_matches": [], "perf_result": None, "gsc_result": None,
    }
    conn.execute(
        "INSERT INTO audit_runs (domain, run_timestamp, performance_score, seo_score, "
        "ai_readiness_score, broken_link_count, result_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("example.com", "2026-08-09T00:00:00", None, 90.0, 100.0, 0, json.dumps(result)),
    )
    conn.commit()
    conn.close()

    sites_path = tmp_path / "sites.yaml"
    sites_path.write_text(
        "sites:\n  - domain: example.com\n    display_name: Example\n"
        "    extra_paths: []\n    banned_terms: []\n"
    )

    monkeypatch.setattr(main_module, "DB_PATH", db_path)
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))
    return db_path


def test_list_sites(temp_env):
    resp = client.get("/api/sites")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["domain"] == "example.com"
    assert data[0]["scores"]["seo"] == 90.0


def test_site_detail_404_for_unknown_domain(temp_env):
    resp = client.get("/api/sites/nonexistent.com")
    assert resp.status_code == 404


def test_site_detail_found(temp_env):
    resp = client.get("/api/sites/example.com")
    assert resp.status_code == 200
    assert resp.json()["report"]["seo"] == 90.0


def test_list_issues(temp_env):
    resp = client.get("/api/issues")
    assert resp.status_code == 200
    assert resp.json() == []


def test_start_run_returns_run_id(temp_env, monkeypatch):
    monkeypatch.setattr(main_module.runs, "start_run", lambda **kwargs: "fake-run-id")
    resp = client.post("/api/runs")
    assert resp.status_code == 200
    assert resp.json() == {"run_id": "fake-run-id"}


def test_start_run_409_when_busy(temp_env, monkeypatch):
    def raise_busy(**kwargs):
        raise RuntimeError("A run is already in progress")
    monkeypatch.setattr(main_module.runs, "start_run", raise_busy)
    resp = client.post("/api/runs")
    assert resp.status_code == 409


def test_stream_run_404_for_unknown_run_id(temp_env):
    resp = client.get("/api/runs/nonexistent/stream")
    assert resp.status_code == 404


def test_lifespan_initializes_db_schema_on_fresh_database(tmp_path, monkeypatch):
    fresh_db_path = str(tmp_path / "brand_new.db")
    sites_path = tmp_path / "sites.yaml"
    sites_path.write_text("sites: []\n")
    monkeypatch.setattr(main_module, "DB_PATH", fresh_db_path)
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))

    with TestClient(app) as fresh_client:
        resp = fresh_client.get("/api/sites")
        assert resp.status_code == 200
        assert resp.json() == []


def test_undefined_api_path_returns_404_not_index_html():
    """Regression test for the serve_spa catch-all's /api/* exclusion guard.

    The catch-all route (web/backend/main.py's serve_spa) is registered
    unconditionally now, independent of whether web/frontend/dist/ has been
    built, specifically so this guard is always live and always exercised by
    this test -- rather than passing "by accident" because no route matched
    at all (which is what happened when the catch-all was only registered
    inside an `if os.path.isdir(_frontend_dist):` block and dist/ didn't
    exist in this checkout).
    """
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")


def test_non_api_path_404s_cleanly_when_frontend_not_built(tmp_path, monkeypatch):
    """When web/frontend/dist/index.html doesn't exist (dist/ is a gitignored
    build artifact, absent on a fresh checkout), a non-API path should hit
    serve_spa's request-time os.path.isfile(index_path) check and 404
    cleanly, rather than crashing or being silently unroutable.

    Points main_module._frontend_dist at a guaranteed-empty tmp_path instead
    of relying on the real web/frontend/dist/ being absent -- that ambient
    assumption doesn't hold on a machine (or CI run) where the frontend has
    already been built, which would make this test flake."""
    empty_dist = tmp_path / "dist"
    empty_dist.mkdir()
    monkeypatch.setattr(main_module, "_frontend_dist", str(empty_dist))

    resp = client.get("/some-client-route")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")


def test_serve_spa_guard_differentiates_api_from_non_api_when_frontend_built(tmp_path, monkeypatch):
    """When dist/index.html doesn't exist, /api/* and non-API paths both 404
    the same way -- so neither test above, alone, proves the `full_path.
    startswith("api/")` guard is what's doing the work (a temporarily broken
    guard would still pass both). Prove it here with a real dist/index.html:
    serve_spa reads main_module._frontend_dist as a module global at request
    time (not at decoration time), so monkeypatching it here actually
    changes the catch-all's behavior on the already-registered route.

    - /api/* must still 404 (the guard fires even though index.html exists)
    - a non-API path must serve the built index.html with 200 (the route is
      genuinely active, not just present-but-inert)
    """
    fake_dist = tmp_path / "dist"
    fake_dist.mkdir()
    (fake_dist / "index.html").write_text(
        "<html><head><title>SEO Audit Dashboard</title></head><body></body></html>"
    )
    monkeypatch.setattr(main_module, "_frontend_dist", str(fake_dist))

    api_resp = client.get("/api/does-not-exist-either")
    assert api_resp.status_code == 404
    assert api_resp.headers["content-type"].startswith("application/json")

    spa_resp = client.get("/some-client-route")
    assert spa_resp.status_code == 200
    assert "SEO Audit Dashboard" in spa_resp.text


def test_list_schedules_returns_defaults_for_configured_sites(temp_env):
    resp = client.get("/api/schedules")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["domain"] == "example.com"
    assert data[0]["enabled"] is False


def test_update_schedule_persists_and_reflects_in_list(temp_env):
    resp = client.put("/api/schedules/example.com", json={
        "enabled": True, "frequency": "weekly", "time_of_day": "09:30", "day_of_week": 2,
    })
    assert resp.status_code == 200

    resp = client.get("/api/schedules")
    data = resp.json()
    assert data[0]["enabled"] is True
    assert data[0]["frequency"] == "weekly"
    assert data[0]["time_of_day"] == "09:30"
    assert data[0]["day_of_week"] == 2


def test_update_schedule_accepts_day_of_week_zero_for_monday(temp_env):
    resp = client.put("/api/schedules/example.com", json={
        "enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0,
    })
    assert resp.status_code == 200

    resp = client.get("/api/schedules")
    data = resp.json()
    assert data[0]["day_of_week"] == 0


def test_update_schedule_rejects_invalid_frequency(temp_env):
    resp = client.put("/api/schedules/example.com", json={
        "enabled": True, "frequency": "hourly", "time_of_day": "09:00", "day_of_week": None,
    })
    assert resp.status_code == 400


def test_update_schedule_rejects_invalid_time_format(temp_env):
    resp = client.put("/api/schedules/example.com", json={
        "enabled": True, "frequency": "daily", "time_of_day": "25:99", "day_of_week": None,
    })
    assert resp.status_code == 400


def test_update_schedule_requires_day_of_week_for_weekly(temp_env):
    resp = client.put("/api/schedules/example.com", json={
        "enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": None,
    })
    assert resp.status_code == 400


def test_flow_b_status_disabled_by_default(temp_env, monkeypatch):
    monkeypatch.delenv("DATAFORSEO_ENABLED", raising=False)
    resp = client.get("/api/flow-b/status")
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False}


def test_flow_b_estimate_403_when_disabled(temp_env, monkeypatch):
    monkeypatch.delenv("DATAFORSEO_ENABLED", raising=False)
    resp = client.get("/api/flow-b/estimate/example.com")
    assert resp.status_code == 403


def test_flow_b_run_403_when_disabled(temp_env, monkeypatch):
    monkeypatch.delenv("DATAFORSEO_ENABLED", raising=False)
    resp = client.post("/api/flow-b/run/example.com", json={"confirm": True})
    assert resp.status_code == 403


def test_flow_b_history_403_when_disabled(temp_env, monkeypatch):
    monkeypatch.delenv("DATAFORSEO_ENABLED", raising=False)
    resp = client.get("/api/flow-b/history/example.com")
    assert resp.status_code == 403


def _enable_flow_b(monkeypatch):
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")


def test_flow_b_status_enabled_when_configured(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    resp = client.get("/api/flow-b/status")
    assert resp.json() == {"enabled": True}


def test_flow_b_estimate_404_for_unknown_domain(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    resp = client.get("/api/flow-b/estimate/nonexistent.com")
    assert resp.status_code == 404


def test_flow_b_estimate_computes_cost_from_site_config(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    resp = client.get("/api/flow-b/estimate/example.com")
    assert resp.status_code == 200
    data = resp.json()
    assert data["keyword_count"] == 0
    assert data["competitor_count"] == 0
    assert data["estimated_cost_usd"] == pytest.approx(0.02)


def test_flow_b_run_400_when_not_confirmed(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    resp = client.post("/api/flow-b/run/example.com", json={"confirm": False})
    assert resp.status_code == 400


def test_flow_b_run_404_for_unknown_domain(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    resp = client.post("/api/flow-b/run/nonexistent.com", json={"confirm": True})
    assert resp.status_code == 404


def test_flow_b_run_persists_and_returns_results(temp_env, monkeypatch):
    _enable_flow_b(monkeypatch)
    monkeypatch.setattr(main_module.dataforseo, "fetch_rank_tracking", lambda *a, **k: [{"keyword": "widgets", "position": 2}])
    monkeypatch.setattr(main_module.dataforseo, "fetch_keyword_gap", lambda *a, **k: [])
    monkeypatch.setattr(main_module.dataforseo, "fetch_backlinks_summary", lambda *a, **k: {"referring_domains": 5, "total_backlinks": 50})

    resp = client.post("/api/flow-b/run/example.com", json={"confirm": True})

    assert resp.status_code == 200
    data = resp.json()
    assert data["rank_tracking"] == [{"keyword": "widgets", "position": 2}]
    assert data["backlinks"] == {"referring_domains": 5, "total_backlinks": 50}
    assert data["keyword_ideas"] == []

    history = client.get("/api/flow-b/history/example.com").json()
    assert history["rank_tracking"] == [{"keyword": "widgets", "position": 2}]
    assert history["backlinks"]["referring_domains"] == 5
    assert history["keyword_ideas"] is None


def test_flow_b_run_fetches_and_persists_keyword_ideas_when_target_keywords_configured(temp_env, monkeypatch, tmp_path):
    _enable_flow_b(monkeypatch)

    sites_path = tmp_path / "sites_with_keywords.yaml"
    sites_path.write_text(
        "sites:\n"
        "  - domain: example.com\n"
        "    display_name: Example\n"
        "    extra_paths: []\n"
        "    banned_terms: []\n"
        "    target_keywords: [widgets]\n"
    )
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))

    monkeypatch.setattr(main_module.dataforseo, "fetch_rank_tracking", lambda *a, **k: [])
    monkeypatch.setattr(main_module.dataforseo, "fetch_keyword_gap", lambda *a, **k: [])
    monkeypatch.setattr(main_module.dataforseo, "fetch_backlinks_summary", lambda *a, **k: {"referring_domains": 1, "total_backlinks": 2})
    monkeypatch.setattr(
        main_module.dataforseo, "fetch_keyword_ideas",
        lambda *a, **k: [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
    )

    resp = client.post("/api/flow-b/run/example.com", json={"confirm": True})

    assert resp.status_code == 200
    data = resp.json()
    assert data["keyword_ideas"] == [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}]

    history = client.get("/api/flow-b/history/example.com").json()
    assert history["keyword_ideas"] == [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}]


def test_flow_b_estimate_handles_explicit_null_keywords_in_yaml(temp_env, monkeypatch, tmp_path):
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")

    sites_path = tmp_path / "sites_null.yaml"
    sites_path.write_text(
        "sites:\n"
        "  - domain: example.com\n"
        "    display_name: Example\n"
        "    extra_paths: []\n"
        "    banned_terms: []\n"
        "    target_keywords:\n"
        "    competitors:\n"
    )
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))

    resp = client.get("/api/flow-b/estimate/example.com")

    assert resp.status_code == 200
    data = resp.json()
    assert data["keyword_count"] == 0
    assert data["competitor_count"] == 0


def test_flow_b_run_handles_explicit_null_keywords_in_yaml(temp_env, monkeypatch, tmp_path):
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")

    sites_path = tmp_path / "sites_null2.yaml"
    sites_path.write_text(
        "sites:\n"
        "  - domain: example.com\n"
        "    display_name: Example\n"
        "    extra_paths: []\n"
        "    banned_terms: []\n"
        "    target_keywords:\n"
        "    competitors:\n"
    )
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))
    monkeypatch.setattr(main_module.dataforseo, "fetch_backlinks_summary", lambda *a, **k: {"referring_domains": 1, "total_backlinks": 2})

    resp = client.post("/api/flow-b/run/example.com", json={"confirm": True})

    assert resp.status_code == 200


def test_adhoc_run_starts_and_returns_run_id(temp_env, monkeypatch):
    monkeypatch.setattr(main_module, "validate_public_url", lambda u: "https://example.com")
    monkeypatch.setattr(main_module.runs, "start_run", lambda **kwargs: "fake-run-id")
    resp = client.post("/api/adhoc/run", json={"url": "example.com"})
    assert resp.status_code == 200
    assert resp.json() == {"run_id": "fake-run-id"}


def test_adhoc_run_calls_start_run_with_adhoc_url_not_domain(temp_env, monkeypatch):
    monkeypatch.setattr(main_module, "validate_public_url", lambda u: "https://example.com")
    captured_kwargs = {}
    def fake_start_run(**kwargs):
        captured_kwargs.update(kwargs)
        return "fake-run-id"
    monkeypatch.setattr(main_module.runs, "start_run", fake_start_run)

    client.post("/api/adhoc/run", json={"url": "example.com"})

    assert captured_kwargs.get("adhoc_url") == "https://example.com"
    assert "domain" not in captured_kwargs


def test_adhoc_run_400_on_invalid_url(temp_env, monkeypatch):
    def raise_invalid(u):
        raise ValueError("Unsupported URL scheme: 'ftp'. Only http and https are allowed.")
    monkeypatch.setattr(main_module, "validate_public_url", raise_invalid)
    resp = client.post("/api/adhoc/run", json={"url": "ftp://example.com"})
    assert resp.status_code == 400


def test_adhoc_run_409_when_busy(temp_env, monkeypatch):
    monkeypatch.setattr(main_module, "validate_public_url", lambda u: "https://example.com")
    def raise_busy(**kwargs):
        raise RuntimeError("A run is already in progress")
    monkeypatch.setattr(main_module.runs, "start_run", raise_busy)
    resp = client.post("/api/adhoc/run", json={"url": "example.com"})
    assert resp.status_code == 409


def test_adhoc_history_empty(temp_env):
    resp = client.get("/api/adhoc/history")
    assert resp.status_code == 200
    assert resp.json() == []


def test_adhoc_history_returns_persisted_runs(temp_env):
    from src.db import insert_adhoc_run
    insert_adhoc_run(
        temp_env, domain="example.com", url="https://example.com",
        run_timestamp="2026-08-09T00:00:00", performance_score=None,
        seo_score=90.0, ai_readiness_score=100.0, broken_link_count=0,
        result_json='{"performance": null, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0}',
    )
    resp = client.get("/api/adhoc/history")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["domain"] == "example.com"
    assert data[0]["report"]["seo"] == 90.0
