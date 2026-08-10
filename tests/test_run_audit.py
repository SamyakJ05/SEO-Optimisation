import json
import sys
from unittest.mock import patch

import pytest

import run_audit
from run_audit import audit_one_site, build_result_json, filter_sites_by_domain


def test_build_result_json_includes_pages_crawled():
    """Regression test for the bug Task 6's live smoke test found: pages_crawled
    (and every other field build_site_report returns besides domain/display_name/
    broken_link_count -- broken_link_count is persisted as its own insert_run()
    column, not duplicated into the JSON blob -- and besides "scores", whose
    contents are merged in flattened rather than nested) must survive into the
    persisted result_json, not get silently dropped by a hand-maintained key
    allowlist."""
    report = {
        "domain": "example.com", "display_name": "Example",
        "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 100.0},
        "broken_link_count": 0, "pages_crawled": 3, "seo_data": {}, "broken_links": [],
        "ai_result": {}, "policy_matches": [], "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": []},
    }

    result_json = build_result_json(report)
    parsed = json.loads(result_json)

    expected_keys = set(report.keys()) - {"domain", "display_name", "broken_link_count", "scores"}
    assert expected_keys.issubset(parsed.keys())
    assert set(report["scores"].keys()).issubset(parsed.keys())
    assert parsed["pages_crawled"] == 3


def test_audit_one_site_multi_page_orchestration():
    """Committed version of the manual verification script from Task 4 -- exercises
    the full per-page loop (extract_seo_data, analyze_js_shell, check_banned_terms,
    build_site_report) against a synthetic 2-page crawl result, with no live network
    or subprocess calls."""
    site_cfg = {"domain": "example.com", "display_name": "Example", "extra_paths": [], "banned_terms": [], "max_pages": 2}

    fake_crawl_result = {
        "domain": "example.com",
        "pages": [
            {"path": "https://example.com/", "raw": {"text": "<html><body>hi</body></html>", "status": 200, "error": None},
             "rendered": {"text": "hi", "html": "<html><head><title>Home</title></head><body><h1>Home</h1>hi</body></html>", "error": None}},
            {"path": "https://example.com/about", "raw": {"text": "<html><body>about</body></html>", "status": 200, "error": None},
             "rendered": {"text": "about", "html": "<html><head><title>About</title></head><body><h1>About</h1>about</body></html>", "error": None}},
        ],
        "robots_txt": None,
        "sitemap_xml": None,
    }

    with patch("run_audit.crawl_site", return_value=fake_crawl_result), \
         patch("run_audit.check_broken_links", return_value=[]), \
         patch("run_audit.run_performance_checks", return_value=None), \
         patch("run_audit.run_search_console_checks", return_value=None):
        report = audit_one_site(site_cfg)

    assert report is not None
    assert report["pages_crawled"] == 2

    result_json = build_result_json(report)
    parsed = json.loads(result_json)
    assert parsed["pages_crawled"] == 2


def test_filter_sites_by_domain_no_filter_returns_all():
    sites = [{"domain": "a.com"}, {"domain": "b.com"}]
    assert filter_sites_by_domain(sites, None) == sites


def test_filter_sites_by_domain_matches_one():
    sites = [{"domain": "a.com"}, {"domain": "b.com"}]
    assert filter_sites_by_domain(sites, "b.com") == [{"domain": "b.com"}]


def test_filter_sites_by_domain_no_match_returns_none():
    sites = [{"domain": "a.com"}]
    assert filter_sites_by_domain(sites, "nonexistent.com") is None


def test_main_skips_dashboard_rendering_when_domain_filter_used(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text(
        "sites:\n"
        "  - domain: a.com\n    display_name: A\n    extra_paths: []\n    banned_terms: []\n"
        "  - domain: b.com\n    display_name: B\n    extra_paths: []\n    banned_terms: []\n"
    )
    out_dir = tmp_path / "out"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--sites", str(sites_yaml), "--out", str(out_dir), "--domain", "a.com"])
    monkeypatch.setattr(run_audit, "audit_one_site", lambda site_cfg: None)
    render_calls = []
    monkeypatch.setattr(run_audit, "render_dashboard", lambda *a, **k: render_calls.append(a))

    run_audit.main()

    assert render_calls == []


def test_main_renders_dashboard_when_no_domain_filter(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text(
        "sites:\n  - domain: a.com\n    display_name: A\n    extra_paths: []\n    banned_terms: []\n"
    )
    out_dir = tmp_path / "out"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--sites", str(sites_yaml), "--out", str(out_dir)])
    monkeypatch.setattr(run_audit, "audit_one_site", lambda site_cfg: None)
    render_calls = []
    monkeypatch.setattr(run_audit, "render_dashboard", lambda *a, **k: render_calls.append(a))

    run_audit.main()

    assert len(render_calls) == 1


def test_main_adhoc_url_builds_synthetic_site_cfg_and_calls_audit_one_site(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites: []\n")
    out_dir = tmp_path / "out"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [
        "run_audit.py", "--sites", str(sites_yaml), "--out", str(out_dir),
        "--adhoc-url", "example.com",
    ])
    monkeypatch.setattr(run_audit, "validate_public_url", lambda u: "https://example.com")

    captured_cfg = {}

    def fake_audit_one_site(site_cfg):
        captured_cfg.update(site_cfg)
        return {
            "domain": "example.com", "display_name": "example.com",
            "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 100.0, "overall": 94.0},
            "broken_link_count": 0, "pages_crawled": 1, "seo_data": {}, "broken_links": [],
            "ai_result": {}, "policy_matches": [], "perf_result": None, "gsc_result": None,
            "schema_result": {"entities": []},
        }

    monkeypatch.setattr(run_audit, "audit_one_site", fake_audit_one_site)
    render_calls = []
    monkeypatch.setattr(run_audit, "render_dashboard", lambda *a, **k: render_calls.append(a))
    insert_calls = []
    monkeypatch.setattr(run_audit, "insert_adhoc_run", lambda *a, **k: insert_calls.append((a, k)) or 1)
    insert_run_calls = []
    monkeypatch.setattr(run_audit, "insert_run", lambda *a, **k: insert_run_calls.append((a, k)) or 1)

    run_audit.main()

    assert captured_cfg["domain"] == "example.com"
    assert captured_cfg["display_name"] == "example.com"
    assert captured_cfg["extra_paths"] == []
    assert captured_cfg["banned_terms"] == []
    assert captured_cfg["max_pages"] == 5

    assert len(insert_calls) == 1
    assert insert_run_calls == []
    assert render_calls == []


def test_main_adhoc_url_invalid_url_exits_nonzero(tmp_path, monkeypatch, capsys):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites: []\n")
    out_dir = tmp_path / "out"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [
        "run_audit.py", "--sites", str(sites_yaml), "--out", str(out_dir),
        "--adhoc-url", "ftp://example.com",
    ])

    def raise_invalid(u):
        raise ValueError("Unsupported URL scheme: 'ftp'. Only http and https are allowed.")
    monkeypatch.setattr(run_audit, "validate_public_url", raise_invalid)

    with pytest.raises(SystemExit) as exc_info:
        run_audit.main()

    assert exc_info.value.code != 0


def test_main_adhoc_url_audit_failure_exits_nonzero(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites: []\n")
    out_dir = tmp_path / "out"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [
        "run_audit.py", "--sites", str(sites_yaml), "--out", str(out_dir),
        "--adhoc-url", "example.com",
    ])
    monkeypatch.setattr(run_audit, "validate_public_url", lambda u: "https://example.com")
    monkeypatch.setattr(run_audit, "audit_one_site", lambda site_cfg: None)

    with pytest.raises(SystemExit) as exc_info:
        run_audit.main()

    assert exc_info.value.code != 0


def test_build_result_json_includes_schema_result():
    report = {
        "domain": "example.com", "display_name": "Example",
        "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0, "schema": 85.0},
        "broken_link_count": 0, "pages_crawled": 1, "seo_data": {}, "broken_links": [],
        "ai_result": {}, "policy_matches": [], "perf_result": None, "gsc_result": None,
        "schema_result": {"entities": []},
    }

    result_json = build_result_json(report)
    parsed = json.loads(result_json)

    assert parsed["schema_result"] == {"entities": []}
    assert parsed["schema"] == 85.0


def test_main_doctor_flag_exits_zero_when_all_checks_pass(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites:\n  - domain: example.com\n")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--sites", str(sites_yaml), "--doctor"])
    monkeypatch.setattr(run_audit, "run_checks", lambda *a, **k: [{"name": "A", "status": "pass", "message": "ok"}])

    with pytest.raises(SystemExit) as exc_info:
        run_audit.main()

    assert exc_info.value.code == 0


def test_main_doctor_flag_exits_one_when_any_check_fails(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites:\n  - domain: example.com\n")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--sites", str(sites_yaml), "--doctor"])
    monkeypatch.setattr(run_audit, "run_checks", lambda *a, **k: [{"name": "A", "status": "fail", "message": "broken"}])

    with pytest.raises(SystemExit) as exc_info:
        run_audit.main()

    assert exc_info.value.code == 1


def test_main_doctor_flag_does_not_run_an_audit(tmp_path, monkeypatch):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites:\n  - domain: example.com\n")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--sites", str(sites_yaml), "--doctor"])
    monkeypatch.setattr(run_audit, "run_checks", lambda *a, **k: [{"name": "A", "status": "pass", "message": "ok"}])
    audit_calls = []
    monkeypatch.setattr(run_audit, "audit_one_site", lambda site_cfg: audit_calls.append(site_cfg) or None)

    with pytest.raises(SystemExit):
        run_audit.main()

    assert audit_calls == []
