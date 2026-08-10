# Pre-flight Doctor Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `--doctor` flag to `run_audit.py` that verifies the environment is
correctly set up before an audit runs — Python version, required packages, Playwright's
Chromium browser, sites config validity, write access (all required, block a run if
failing), plus informational warnings for optional integrations this tool already degrades
gracefully without (PageSpeed API, Search Console, DataForSEO/Flow B, web dashboard build).

**Architecture:** A new standalone module, `src/doctor.py`, with one small check function
per concern (each returning `{"name", "status", "message"}`), a `run_checks()` orchestrator,
and a `print_report()` formatter/exit-code-decider. Wired into `run_audit.py`'s existing
`main()` as an early-return branch, same pattern as the existing `--adhoc-url` branch.

**Tech Stack:** Python stdlib (`importlib.util`, `os`, `sys`) plus the already-installed
`yaml`/`playwright` — no new dependency.

## Global Constraints

- **Two severities only**: `"pass"`, `"warn"`, `"fail"`. Only `"fail"` affects the exit
  code — a `"warn"`-only report still exits `0`, matching this tool's existing philosophy
  that unconfigured optional integrations (PageSpeed, GSC, Flow B) are a normal, supported
  state, not an error state.
- **No side effects beyond read-only probes.** No file writes, no network calls, no browser
  launch — the Playwright check resolves `chromium.executable_path` and checks it exists on
  disk, it never launches a browser.
- **Reuse `web.backend.flowb_config.is_flow_b_enabled()`** for the Flow B check — do not
  reimplement the three-env-var logic.
- **No live network calls, no live browser launches in automated tests** — matches every
  prior sub-project. Task 4's live check runs the real `--doctor` flag against this actual
  dev environment (a legitimate, fast, side-effect-free thing to do live, unlike a full
  audit crawl) rather than needing an external target.

---

### Task 1: `src/doctor.py` — the checks

**Files:**
- Create: `src/doctor.py`
- Test: `tests/test_doctor.py`

**Interfaces:**
- Produces: `run_checks(sites_path: str, out_dir: str = "reports") -> list[dict]` (each dict:
  `{"name": str, "status": "pass" | "warn" | "fail", "message": str}`),
  `print_report(checks: list[dict]) -> bool` (prints the formatted report, returns `True`
  iff there are zero `"fail"` entries). Consumed by Task 2.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_doctor.py
import os
from unittest.mock import MagicMock, patch

import pytest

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


def test_check_write_access_passes_for_writable_tmp_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _check_write_access(str(tmp_path / "reports"))
    assert result["status"] == "pass"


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_doctor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.doctor'`

- [ ] **Step 3: Write the implementation**

```python
# src/doctor.py
"""Pre-flight environment checks -- `python run_audit.py --doctor` runs these
before any audit work happens, so a missing dependency or unconfigured
environment surfaces as an actionable report instead of a raw exception
partway through a run."""
import importlib.util
import os
import sys

import yaml
from playwright.sync_api import sync_playwright

from web.backend import flowb_config

REQUIRED_PACKAGES = ["requests", "bs4", "lxml", "yaml", "jinja2", "playwright"]


def _check_python_version() -> dict:
    version = sys.version_info
    ok = version >= (3, 11)
    version_str = f"{version.major}.{version.minor}.{version.micro}"
    message = f"{version_str} (>= 3.11 required)" if ok else f"{version_str} -- Python 3.11+ required"
    return {"name": "Python version", "status": "pass" if ok else "fail", "message": message}


def _check_required_packages() -> dict:
    missing = [pkg for pkg in REQUIRED_PACKAGES if importlib.util.find_spec(pkg) is None]
    if missing:
        return {
            "name": "Required packages",
            "status": "fail",
            "message": f"Missing: {', '.join(missing)} -- run: pip install -r requirements.txt",
        }
    return {"name": "Required packages", "status": "pass", "message": ", ".join(REQUIRED_PACKAGES)}


def _check_playwright_chromium() -> dict:
    try:
        with sync_playwright() as p:
            executable_path = p.chromium.executable_path
    except Exception as exc:
        return {
            "name": "Playwright Chromium browser",
            "status": "fail",
            "message": f"Could not resolve Chromium executable path ({exc}) -- run: playwright install chromium",
        }
    if not executable_path or not os.path.exists(executable_path):
        return {
            "name": "Playwright Chromium browser",
            "status": "fail",
            "message": "Chromium browser not installed -- run: playwright install chromium",
        }
    return {"name": "Playwright Chromium browser", "status": "pass", "message": executable_path}


def _check_sites_config(sites_path: str) -> dict:
    if not os.path.isfile(sites_path):
        return {"name": "Sites config", "status": "fail", "message": f"{sites_path} not found"}
    try:
        with open(sites_path) as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        return {"name": "Sites config", "status": "fail", "message": f"{sites_path} is not valid YAML: {exc}"}
    sites = config.get("sites") if isinstance(config, dict) else None
    if not sites or not isinstance(sites, list):
        return {"name": "Sites config", "status": "fail", "message": f"{sites_path} has no non-empty 'sites' list"}
    missing_domain = [i for i, s in enumerate(sites) if not isinstance(s, dict) or not s.get("domain")]
    if missing_domain:
        plural = "y" if len(missing_domain) == 1 else "ies"
        return {
            "name": "Sites config",
            "status": "fail",
            "message": f"{sites_path}: entr{plural} at index {missing_domain} missing 'domain'",
        }
    return {"name": "Sites config", "status": "pass", "message": f"{sites_path} ({len(sites)} sites configured)"}


def _check_write_access(out_dir: str) -> dict:
    cwd_writable = os.access(".", os.W_OK)
    out_parent = out_dir if os.path.isdir(out_dir) else (os.path.dirname(os.path.abspath(out_dir)) or ".")
    out_writable = os.access(out_parent, os.W_OK)
    if cwd_writable and out_writable:
        return {"name": "Write access", "status": "pass", "message": f"current directory, {out_dir}"}
    problems = []
    if not cwd_writable:
        problems.append("current directory")
    if not out_writable:
        problems.append(out_dir)
    return {"name": "Write access", "status": "fail", "message": f"No write access to: {', '.join(problems)}"}


def _check_pagespeed_api_key() -> dict:
    if os.environ.get("PAGESPEED_API_KEY"):
        return {"name": "PageSpeed Insights API key", "status": "pass", "message": "configured"}
    return {
        "name": "PageSpeed Insights API key",
        "status": "warn",
        "message": "PAGESPEED_API_KEY not set -- Performance scores will show as N/A",
    }


def _check_search_console_credentials() -> dict:
    if os.path.isfile("credentials.json"):
        return {"name": "Search Console credentials", "status": "pass", "message": "configured"}
    return {
        "name": "Search Console credentials",
        "status": "warn",
        "message": "credentials.json not found -- Search Console data will show as N/A",
    }


def _check_flow_b() -> dict:
    if flowb_config.is_flow_b_enabled():
        return {"name": "DataForSEO (Flow B)", "status": "pass", "message": "configured"}
    return {"name": "DataForSEO (Flow B)", "status": "warn", "message": "not configured -- Competitive data disabled"}


def _check_frontend_built() -> dict:
    if os.path.isfile(os.path.join("web", "frontend", "dist", "index.html")):
        return {"name": "Web dashboard build", "status": "pass", "message": "built"}
    return {
        "name": "Web dashboard build",
        "status": "warn",
        "message": "web/frontend/dist not built -- web dashboard unavailable until `npm run build`",
    }


def run_checks(sites_path: str, out_dir: str = "reports") -> list[dict]:
    return [
        _check_python_version(),
        _check_required_packages(),
        _check_playwright_chromium(),
        _check_sites_config(sites_path),
        _check_write_access(out_dir),
        _check_pagespeed_api_key(),
        _check_search_console_credentials(),
        _check_flow_b(),
        _check_frontend_built(),
    ]


def print_report(checks: list[dict]) -> bool:
    """Prints the formatted report, returns True iff there were zero failures."""
    print("SEO Audit Tool — Environment Check")
    print("=" * 35)
    labels = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}
    for check in checks:
        print(f"[{labels[check['status']]}] {check['name']}: {check['message']}")

    warn_count = sum(1 for c in checks if c["status"] == "warn")
    fail_count = sum(1 for c in checks if c["status"] == "fail")
    print()
    if fail_count:
        print(f"{warn_count} warning(s), {fail_count} failure(s). Fix failures above before running an audit.")
    elif warn_count:
        print(f"{warn_count} warning(s), 0 failures. Ready to run (warnings are informational).")
    else:
        print("All checks passed. Ready to run.")
    return fail_count == 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_doctor.py -v`
Expected: 22 passed

- [ ] **Step 5: Commit**

```bash
git add src/doctor.py tests/test_doctor.py
git commit -m "Add pre-flight environment checks module"
```

---

### Task 2: Wire `--doctor` into `run_audit.py`

**Files:**
- Modify: `run_audit.py`
- Test: `tests/test_run_audit.py`

**Interfaces:**
- Consumes: `run_checks`, `print_report` (Task 1).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_run_audit.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run_audit.py -v`
Expected: FAIL — `AttributeError: module 'run_audit' has no attribute 'run_checks'` (or
similar — the `--doctor` flag doesn't exist yet)

- [ ] **Step 3: Write the implementation**

In `run_audit.py`, change the imports block from:

```python
from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap
from src.crawler import crawl_site
from src.db import init_db, insert_adhoc_run, insert_run
from src.performance import run_performance_checks
from src.policy_checks import check_banned_terms
from src.report import build_site_report, render_dashboard
from src.search_console import run_search_console_checks
from src.seo_checks import check_broken_links, extract_seo_data
from src.url_validation import validate_public_url
```

to:

```python
from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap
from src.crawler import crawl_site
from src.db import init_db, insert_adhoc_run, insert_run
from src.doctor import print_report, run_checks
from src.performance import run_performance_checks
from src.policy_checks import check_banned_terms
from src.report import build_site_report, render_dashboard
from src.search_console import run_search_console_checks
from src.seo_checks import check_broken_links, extract_seo_data
from src.url_validation import validate_public_url
```

Then in `main()`, change:

```python
    parser.add_argument("--adhoc-url", default=None, help="Audit a single arbitrary URL not in the sites config; writes to adhoc_runs instead of audit_runs, never touches the dashboard")
    args = parser.parse_args()

    if args.adhoc_url:
```

to:

```python
    parser.add_argument("--adhoc-url", default=None, help="Audit a single arbitrary URL not in the sites config; writes to adhoc_runs instead of audit_runs, never touches the dashboard")
    parser.add_argument("--doctor", action="store_true", help="Run environment pre-flight checks and exit (no audit is performed)")
    args = parser.parse_args()

    if args.doctor:
        checks = run_checks(args.sites, args.out)
        ok = print_report(checks)
        sys.exit(0 if ok else 1)

    if args.adhoc_url:
```

(The `--doctor` branch is checked first, before `--adhoc-url` and before the normal
`sites.yaml` loading — it does its own sites-config validation via `run_checks` and never
reaches the rest of `main()`.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_audit.py -v`
Expected: all passed (existing tests + 3 new)

- [ ] **Step 5: Commit**

```bash
git add run_audit.py tests/test_run_audit.py
git commit -m "Add --doctor flag to run_audit.py"
```

---

### Task 3: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Pre-flight environment check" section**

Add after the existing "## Overall health score" section:

```markdown
## Pre-flight environment check

Before your first run (or when troubleshooting), verify your environment is set up
correctly:

```bash
python run_audit.py --sites config/sites.yaml --doctor
```

Checks Python version, required packages, whether Playwright's Chromium browser is
actually installed (the most common setup gap — `pip install` succeeds, but the separate
`playwright install chromium` browser download is easy to forget), your sites config's
validity, and write access to the working directory. Also reports (as warnings, never
failures) whether the optional integrations — PageSpeed API, Search Console, DataForSEO,
the web dashboard build — are configured. Exits non-zero only if a required check fails;
optional integrations being unconfigured is expected and won't block a run.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document the --doctor pre-flight environment check"
```

---

### Task 4: Live smoke test

No source changes expected — this verifies `--doctor` against this actual dev environment,
end to end. Unlike prior sub-projects' live smoke tests, this one needs no live network call
and no live crawl — `--doctor` is entirely local/read-only, so running it for real here is
fast and appropriate.

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (all prior sub-project tests + all doctor-check tests from
Tasks 1-2)

- [ ] **Step 2: Run `--doctor` for real against this repo's actual config**

```bash
source venv/bin/activate
python run_audit.py --sites config/sites.yaml --doctor
echo "exit code: $?"
```

Read the actual output. Confirm: Python version check passes (this repo requires 3.11+,
matching the venv), required packages check passes (this venv has `requirements.txt`
installed), the Playwright Chromium check passes (this machine already has Chromium cached
from every prior sub-project's live smoke tests — if it does NOT pass here, that's a real
environment problem worth investigating, not a doctor-check bug), the sites config check
passes (9 real sites, all with `domain` set), the write-access check passes. Confirm the
optional-integration warnings appear sensibly based on what's actually configured in this
environment (most likely `PAGESPEED_API_KEY`/`credentials.json`/DataForSEO are all
unconfigured here, producing warnings — that's expected, not a bug). Confirm the exit code
is `0` (no required check should fail in a correctly-set-up dev environment).

- [ ] **Step 3: Confirm the failure path live**

```bash
python run_audit.py --sites /tmp/does-not-exist.yaml --doctor
echo "exit code: $?"
```

Confirm the "Sites config" check reports `[FAIL]` with a clear "not found" message, and the
exit code is `1`.

- [ ] **Step 4: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
