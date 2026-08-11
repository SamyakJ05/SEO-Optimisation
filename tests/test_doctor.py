from unittest.mock import MagicMock, patch

from src.doctor import (
    _check_flow_b,
    _check_frontend_built,
    _check_pagespeed_api_key,
    _check_playwright_chromium,
    _check_python_version,
    _check_required_packages,
    _check_search_console_credentials,
    _check_sites_config,
    _check_write_access,
    print_report,
    run_checks,
)


def test_check_python_version_passes_on_current_interpreter():
    # This test suite itself requires 3.11+, so the running interpreter always passes.
    result = _check_python_version()
    assert result["status"] == "pass"


def test_check_required_packages_passes_when_all_present():
    result = _check_required_packages()
    assert result["status"] == "pass"


def test_check_required_packages_fails_when_one_missing(monkeypatch):
    import src.doctor as doctor_module

    def fake_find_spec(name):
        return None if name == "lxml" else object()

    monkeypatch.setattr(doctor_module.importlib.util, "find_spec", fake_find_spec)
    result = _check_required_packages()
    assert result["status"] == "fail"
    assert "lxml" in result["message"]


def test_check_playwright_chromium_passes_when_executable_exists(tmp_path):
    fake_exe = tmp_path / "chromium"
    fake_exe.write_text("")
    mock_chromium = MagicMock()
    mock_chromium.executable_path = str(fake_exe)
    mock_playwright_instance = MagicMock()
    mock_playwright_instance.chromium = mock_chromium
    mock_context_manager = MagicMock()
    mock_context_manager.__enter__ = MagicMock(return_value=mock_playwright_instance)
    mock_context_manager.__exit__ = MagicMock(return_value=False)
    with patch("src.doctor.sync_playwright", return_value=mock_context_manager):
        result = _check_playwright_chromium()
    assert result["status"] == "pass"


def test_check_playwright_chromium_fails_when_executable_missing(tmp_path):
    mock_chromium = MagicMock()
    mock_chromium.executable_path = str(tmp_path / "does-not-exist")
    mock_playwright_instance = MagicMock()
    mock_playwright_instance.chromium = mock_chromium
    mock_context_manager = MagicMock()
    mock_context_manager.__enter__ = MagicMock(return_value=mock_playwright_instance)
    mock_context_manager.__exit__ = MagicMock(return_value=False)
    with patch("src.doctor.sync_playwright", return_value=mock_context_manager):
        result = _check_playwright_chromium()
    assert result["status"] == "fail"
    assert "playwright install chromium" in result["message"]


def test_check_sites_config_fails_when_file_missing(tmp_path):
    result = _check_sites_config(str(tmp_path / "nonexistent.yaml"))
    assert result["status"] == "fail"


def test_check_sites_config_fails_on_invalid_yaml(tmp_path):
    bad = tmp_path / "sites.yaml"
    bad.write_text("sites: [unclosed")
    result = _check_sites_config(str(bad))
    assert result["status"] == "fail"


def test_check_sites_config_fails_on_empty_sites_list(tmp_path):
    empty = tmp_path / "sites.yaml"
    empty.write_text("sites: []\n")
    result = _check_sites_config(str(empty))
    assert result["status"] == "fail"


def test_check_sites_config_fails_when_entry_missing_domain(tmp_path):
    bad = tmp_path / "sites.yaml"
    bad.write_text("sites:\n  - display_name: No Domain\n")
    result = _check_sites_config(str(bad))
    assert result["status"] == "fail"


def test_check_sites_config_passes_on_valid_config(tmp_path):
    good = tmp_path / "sites.yaml"
    good.write_text("sites:\n  - domain: example.com\n    display_name: Example\n")
    result = _check_sites_config(str(good))
    assert result["status"] == "pass"
    assert "1 sites configured" in result["message"]


def test_check_sites_config_fails_clearly_on_non_utf8_file(tmp_path):
    bad = tmp_path / "sites.yaml"
    bad.write_bytes(b"sites:\n  - domain: caf\xe9.example.com\n")
    result = _check_sites_config(str(bad))
    assert result["status"] == "fail"
    assert "UTF-8" in result["message"]


def test_check_write_access_passes_for_writable_tmp_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _check_write_access(str(tmp_path / "reports"))
    assert result["status"] == "pass"


def test_check_write_access_passes_for_nested_nonexistent_out_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _check_write_access(str(tmp_path / "reports" / "subdir" / "deeper"))
    assert result["status"] == "pass"


def test_check_write_access_fails_when_out_dir_path_is_a_regular_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    blocker = tmp_path / "reports"
    blocker.write_text("not a directory")
    result = _check_write_access(str(blocker))
    assert result["status"] == "fail"


def test_check_write_access_fails_when_ancestor_of_out_dir_is_a_regular_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    blocker = tmp_path / "reports"
    blocker.write_text("not a directory")
    result = _check_write_access(str(blocker / "subdir"))
    assert result["status"] == "fail"


def test_check_pagespeed_api_key_warns_when_unset(monkeypatch):
    monkeypatch.delenv("PAGESPEED_API_KEY", raising=False)
    result = _check_pagespeed_api_key()
    assert result["status"] == "warn"


def test_check_pagespeed_api_key_passes_when_set(monkeypatch):
    monkeypatch.setenv("PAGESPEED_API_KEY", "fake-key")
    result = _check_pagespeed_api_key()
    assert result["status"] == "pass"


def test_check_search_console_credentials_warns_when_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _check_search_console_credentials()
    assert result["status"] == "warn"


def test_check_flow_b_warns_when_disabled(monkeypatch):
    import src.doctor as doctor_module

    monkeypatch.setattr(doctor_module.flowb_config, "is_flow_b_enabled", lambda: False)
    result = _check_flow_b()
    assert result["status"] == "warn"


def test_check_flow_b_passes_when_enabled(monkeypatch):
    import src.doctor as doctor_module

    monkeypatch.setattr(doctor_module.flowb_config, "is_flow_b_enabled", lambda: True)
    result = _check_flow_b()
    assert result["status"] == "pass"


def test_check_frontend_built_warns_when_dist_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _check_frontend_built()
    assert result["status"] == "warn"


def test_run_checks_returns_all_nine_checks(tmp_path):
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites:\n  - domain: example.com\n")
    checks = run_checks(str(sites_yaml), str(tmp_path / "reports"))
    assert len(checks) == 9


def test_run_checks_survives_a_check_raising_an_exception(tmp_path, monkeypatch):
    import src.doctor as doctor_module

    def broken_check():
        raise PermissionError("simulated failure")

    monkeypatch.setattr(doctor_module, "_check_flow_b", broken_check)
    sites_yaml = tmp_path / "sites.yaml"
    sites_yaml.write_text("sites:\n  - domain: example.com\n")

    checks = run_checks(str(sites_yaml), str(tmp_path / "reports"))

    assert len(checks) == 9
    flow_b_result = next(c for c in checks if c["name"] == "DataForSEO (Flow B)")
    assert flow_b_result["status"] == "fail"
    assert "simulated failure" in flow_b_result["message"]


def test_print_report_returns_true_when_no_failures(capsys):
    checks = [
        {"name": "A", "status": "pass", "message": "ok"},
        {"name": "B", "status": "warn", "message": "meh"},
    ]
    result = print_report(checks)
    assert result is True
    captured = capsys.readouterr()
    assert "[PASS] A" in captured.out
    assert "[WARN] B" in captured.out


def test_print_report_returns_false_when_any_failure(capsys):
    checks = [
        {"name": "A", "status": "pass", "message": "ok"},
        {"name": "B", "status": "fail", "message": "broken"},
    ]
    result = print_report(checks)
    assert result is False
    captured = capsys.readouterr()
    assert "[FAIL] B" in captured.out
