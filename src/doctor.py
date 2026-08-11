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
        with open(sites_path, encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except UnicodeDecodeError as exc:
        return {"name": "Sites config", "status": "fail", "message": f"{sites_path} is not valid UTF-8: {exc}"}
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
    out_abspath = os.path.abspath(out_dir)
    if os.path.exists(out_abspath) and not os.path.isdir(out_abspath):
        return {
            "name": "Write access",
            "status": "fail",
            "message": f"{out_dir} exists and is not a directory",
        }
    out_parent = out_abspath
    while not os.path.isdir(out_parent):
        parent = os.path.dirname(out_parent)
        if parent == out_parent:
            break
        out_parent = parent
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
    checks = []
    for name, fn in [
        ("Python version", _check_python_version),
        ("Required packages", _check_required_packages),
        ("Playwright Chromium browser", _check_playwright_chromium),
        ("Sites config", lambda: _check_sites_config(sites_path)),
        ("Write access", lambda: _check_write_access(out_dir)),
        ("PageSpeed Insights API key", _check_pagespeed_api_key),
        ("Search Console credentials", _check_search_console_credentials),
        ("DataForSEO (Flow B)", _check_flow_b),
        ("Web dashboard build", _check_frontend_built),
    ]:
        try:
            checks.append(fn())
        except Exception as exc:
            checks.append({"name": name, "status": "fail", "message": f"Check raised an unexpected error: {exc}"})
    return checks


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
