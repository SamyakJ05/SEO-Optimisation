# tests/test_main_api.py
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from web.backend import main as main_module
from web.backend.main import app

client = TestClient(app)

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
def temp_env(tmp_path, monkeypatch):
    db_path = str(tmp_path / "audit_history.db")
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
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
