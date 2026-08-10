# Ad-hoc Website Scoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a user score any URL — not just a domain in `config/sites.yaml` — through a
new "Score a Site" web page, running the exact same audit pipeline configured sites use,
stored separately so it never pollutes Overview/Trends/dashboard.

**Architecture:** `run_audit.py` gains an `--adhoc-url` mode that builds a synthetic
one-off site config and runs it through the existing `audit_one_site` pipeline, writing to
a new `adhoc_runs` table instead of `audit_runs`. The web backend exposes this through the
**existing** run-tracking/SSE machinery (`runs.start_run`/`/api/runs/{id}/stream`) plus two
new routes. A new `src/url_validation.py` module guards against SSRF before any fetch ever
happens. The frontend gets a new page reusing a `ReportSections` component extracted from
`SiteDetail.tsx`.

**Tech Stack:** Python 3.11+ (stdlib `ipaddress`/`socket` for SSRF checks), FastAPI, SQLite,
React/TypeScript — no new dependencies.

## Global Constraints

- **SSRF protection is mandatory, not optional.** Every path that turns user input into a
  network fetch (the API route AND the CLI's `--adhoc-url` handling) must call
  `src.url_validation.validate_public_url` first. Never fetch a URL that hasn't passed
  through it.
- **`adhoc_runs` is fully separate from `audit_runs`.** Nothing in this plan writes an
  ad-hoc result into `audit_runs`, triggers `render_dashboard`, or causes an ad-hoc domain
  to appear on `/`（Overview), `/trends`, or `/audit` (Site Audit/issues) — those pages only
  ever read `audit_runs` and `config/sites.yaml`, both untouched by this plan.
- **Reuse the existing run/SSE machinery.** Do not build a second job-tracking system or a
  second streaming endpoint. `web/backend/runs.py`'s `start_run`/`get_job`/
  `stream_lines_from` and the existing `GET /api/runs/{run_id}/stream` route are reused
  as-is (`start_run` gains one new optional parameter; the route itself does not change).
- **All new SQLite connections use `sqlite3.connect(db_path, timeout=10)`**, matching every
  existing query module in this codebase.
- **No live network calls, no live DNS resolution, no live subprocess/Playwright calls in
  any automated test.** `socket.getaddrinfo` is mocked in every SSRF-guard test;
  `audit_one_site`/`crawl_site` are mocked in every `run_audit.py` test — matching every
  prior sub-project's testing approach in this codebase.
- **This frontend has no test runner** (confirmed absent in every prior sub-project that
  touched it) — frontend verification is `npm run build` (TypeScript + Vite) plus a live
  smoke test in the final task.

---

### Task 1: URL validation (SSRF guard)

**Files:**
- Create: `src/url_validation.py`
- Test: `tests/test_url_validation.py`

**Interfaces:**
- Produces: `validate_public_url(raw_url: str) -> str` — returns a normalized URL (scheme
  defaulted to `https` if the input had none, otherwise unchanged) safe to fetch, or raises
  `ValueError` with a user-facing message. Consumed by Task 3 (`run_audit.py`) and Task 5
  (the API route).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_url_validation.py
import socket
from unittest.mock import patch

import pytest

from src.url_validation import validate_public_url


def test_valid_public_url_passes():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example.com")
    assert result == "https://example.com"


def test_adds_https_scheme_when_missing():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example.com/path")
    assert result == "https://example.com/path"


def test_preserves_explicit_http_scheme():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("http://example.com")
    assert result == "http://example.com"


def test_rejects_non_http_scheme():
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        validate_public_url("ftp://example.com")


def test_rejects_javascript_scheme():
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        validate_public_url("javascript:alert(1)")


def test_rejects_localhost():
    with pytest.raises(ValueError, match="localhost"):
        validate_public_url("localhost")


def test_rejects_url_with_no_hostname():
    with pytest.raises(ValueError, match="must include a domain"):
        validate_public_url("https:///path")


def test_rejects_unresolvable_domain():
    with patch("src.url_validation.socket.getaddrinfo", side_effect=socket.gaierror("not found")):
        with pytest.raises(ValueError, match="Could not resolve"):
            validate_public_url("this-domain-does-not-exist-xyz.invalid")


def test_rejects_private_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('10.0.0.5', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("internal.example.com")


def test_rejects_loopback_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('127.0.0.1', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("sneaky.example.com")


def test_rejects_link_local_metadata_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('169.254.169.254', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("metadata.example.com")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_url_validation.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.url_validation'`

- [ ] **Step 3: Write the implementation**

```python
# src/url_validation.py
"""Validates and normalizes user-supplied ad-hoc URLs before any network fetch --
blocks non-http(s) schemes and private/loopback/link-local/reserved/multicast
targets to prevent SSRF against internal services (e.g. cloud metadata
endpoints, admin panels on localhost). Does NOT defend against DNS rebinding
(a hostname resolving differently between this check and the actual fetch) --
an accepted limitation for this self-hosted, single-owner tool, not an
oversight."""
import ipaddress
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES = ("http", "https")


def validate_public_url(raw_url: str) -> str:
    candidate = raw_url.strip()
    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}. Only http and https are allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must include a domain.")
    if hostname.lower() == "localhost":
        raise ValueError("Cannot audit localhost.")

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        raise ValueError(f"Could not resolve domain: {hostname}")

    for info in addr_infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Cannot audit internal/private network addresses ({ip}).")

    return candidate
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_url_validation.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add src/url_validation.py tests/test_url_validation.py
git commit -m "Add SSRF-hardened URL validation for ad-hoc scoring"
```

---

### Task 2: `adhoc_runs` table + insert function

**Files:**
- Modify: `src/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Consumes: existing `init_db(db_path: str) -> None`.
- Produces: `adhoc_runs` table (created via `init_db`), and
  `insert_adhoc_run(db_path: str, domain: str, url: str, run_timestamp: str,
  performance_score, seo_score: float, ai_readiness_score: float,
  broken_link_count: int, result_json: str) -> int` — consumed by Task 3.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_db.py`:

```python
def test_init_db_creates_adhoc_runs_table(tmp_path):
    db_path = str(tmp_path / "test7.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "adhoc_runs" in tables
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db.py -v`
Expected: FAIL — `assert "adhoc_runs" in tables`

- [ ] **Step 3: Write the implementation**

In `src/db.py`, add this constant after `BACKLINK_SNAPSHOTS_SCHEMA`:

```python
ADHOC_RUNS_SCHEMA = """
CREATE TABLE IF NOT EXISTS adhoc_runs (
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
```

Add `conn.execute(ADHOC_RUNS_SCHEMA)` to `init_db`, right after the existing
`conn.execute(BACKLINK_SNAPSHOTS_SCHEMA)` line (before the `PRAGMA journal_mode=WAL` line).

Add this function at the end of `src/db.py`, after `get_history`:

```python
def insert_adhoc_run(
    db_path: str,
    domain: str,
    url: str,
    run_timestamp: str,
    performance_score,
    seo_score: float,
    ai_readiness_score: float,
    broken_link_count: int,
    result_json: str,
) -> int:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        cur = conn.execute(
            """INSERT INTO adhoc_runs
               (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (domain, url, run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count, result_json),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/db.py tests/test_db.py
git commit -m "Add adhoc_runs table and insert_adhoc_run for ad-hoc website scoring"
```

---

### Task 3: `run_audit.py --adhoc-url` mode

**Files:**
- Modify: `run_audit.py`
- Test: `tests/test_run_audit.py`

**Interfaces:**
- Consumes: `validate_public_url` (Task 1), `insert_adhoc_run` (Task 2), existing
  `audit_one_site`/`build_result_json`.
- Produces: `--adhoc-url` CLI flag — consumed by Task 5's `runs.start_run`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_run_audit.py` (the file already has `import sys` and
`import run_audit` at the top from a prior sub-project):

```python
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
            "scores": {"performance": None, "seo": 90.0, "ai_readiness": 100.0, "ui_ux": 85.0, "policy": 100.0},
            "broken_link_count": 0, "pages_crawled": 1, "seo_data": {}, "broken_links": [],
            "ai_result": {}, "policy_matches": [], "perf_result": None, "gsc_result": None,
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
```

Add `import pytest` to the top of `tests/test_run_audit.py` if it isn't already imported
(check first — do not add a duplicate import line).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run_audit.py -v`
Expected: FAIL — `AttributeError: module 'run_audit' has no attribute 'validate_public_url'`
(or similar — the `--adhoc-url` flag doesn't exist yet)

- [ ] **Step 3: Write the implementation**

In `run_audit.py`, change the imports block from:

```python
from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap
from src.crawler import crawl_site
from src.db import init_db, insert_run
from src.performance import run_performance_checks
from src.policy_checks import check_banned_terms
from src.report import build_site_report, render_dashboard
from src.search_console import run_search_console_checks
from src.seo_checks import check_broken_links, extract_seo_data
```

to:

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

In `main()`, change:

```python
    parser.add_argument("--domain", default=None, help="Audit only this one domain from the config, instead of every configured site")
    args = parser.parse_args()

    with open(args.sites) as f:
        config = yaml.safe_load(f)
```

to:

```python
    parser.add_argument("--domain", default=None, help="Audit only this one domain from the config, instead of every configured site")
    parser.add_argument("--adhoc-url", default=None, help="Audit a single arbitrary URL not in the sites config; writes to adhoc_runs instead of audit_runs, never touches the dashboard")
    args = parser.parse_args()

    if args.adhoc_url:
        try:
            validated_url = validate_public_url(args.adhoc_url)
        except ValueError as exc:
            logger.error("Invalid --adhoc-url: %s", exc)
            sys.exit(1)

        hostname = urlparse(validated_url).hostname
        site_cfg = {"domain": hostname, "display_name": hostname, "extra_paths": [], "banned_terms": [], "max_pages": 5}

        db_path = "audit_history.db"
        init_db(db_path)

        run_timestamp = datetime.datetime.now().isoformat(timespec="seconds")
        logger.info("Auditing (ad-hoc) %s", hostname)
        report = audit_one_site(site_cfg)
        if report is None:
            logger.error("Ad-hoc audit failed for %s", hostname)
            sys.exit(1)

        insert_adhoc_run(
            db_path,
            domain=report["domain"],
            url=validated_url,
            run_timestamp=run_timestamp,
            performance_score=report["scores"]["performance"],
            seo_score=report["scores"]["seo"],
            ai_readiness_score=report["scores"]["ai_readiness"],
            broken_link_count=report["broken_link_count"],
            result_json=build_result_json(report),
        )

        s = report["scores"]
        fmt = lambda v: "N/A" if v is None else f"{v:.0f}"
        print(f"\n{'Domain':<30}{'Perf':<8}{'SEO':<8}{'AI':<8}{'UI/UX':<8}{'Policy':<8}{'Broken':<8}")
        print(f"{report['domain']:<30}{fmt(s['performance']):<8}{fmt(s['seo']):<8}{fmt(s['ai_readiness']):<8}"
              f"{fmt(s['ui_ux']):<8}{fmt(s['policy']):<8}{report['broken_link_count']:<8}")
        return

    with open(args.sites) as f:
        config = yaml.safe_load(f)
```

Add `from urllib.parse import urlparse` to the top imports (standard library, alongside the
existing `import` lines — place it with the other stdlib imports at the very top of the
file, before the `import yaml` / `from bs4 import BeautifulSoup` third-party imports).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_audit.py -v`
Expected: all passed (existing tests + 3 new)

- [ ] **Step 5: Commit**

```bash
git add run_audit.py tests/test_run_audit.py
git commit -m "Add --adhoc-url mode to run_audit.py for scoring arbitrary URLs"
```

---

### Task 4: `list_adhoc_history` query

**Files:**
- Modify: `web/backend/db_queries.py`
- Test: `tests/test_db_queries.py`

**Interfaces:**
- Produces: `list_adhoc_history(db_path: str, limit: int = 20) -> list[dict]` — each dict
  `{"id": int, "domain": str, "url": str, "run_timestamp": str, "report": dict}` (report is
  the parsed `result_json`), newest first. Consumed by Task 5's API route.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db_queries.py`. First check the file's existing `seeded_db` fixture —
it only creates the `audit_runs` table via a hand-rolled `SCHEMA` constant (not the real
`init_db`), so add a small local schema/fixture for `adhoc_runs` in this test rather than
relying on `seeded_db`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db_queries.py -v`
Expected: FAIL — `ImportError: cannot import name 'list_adhoc_history'`

- [ ] **Step 3: Write the implementation**

Append to `web/backend/db_queries.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db_queries.py -v`
Expected: all passed (existing tests + 3 new)

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Add list_adhoc_history query for the ad-hoc scoring history list"
```

---

### Task 5: Ad-hoc API routes

**Files:**
- Modify: `web/backend/runs.py`
- Modify: `web/backend/main.py`
- Test: `tests/test_main_api.py`

**Interfaces:**
- Consumes: `validate_public_url` (Task 1), `list_adhoc_history` (Task 4), existing
  `runs.start_run`/`get_job`/`stream_lines_from`.
- Produces: `POST /api/adhoc/run`, `GET /api/adhoc/history` — consumed by Task 6's frontend
  API client.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_main_api.py` (uses the existing `temp_env` fixture):

```python
def test_adhoc_run_starts_and_returns_run_id(temp_env, monkeypatch):
    monkeypatch.setattr(main_module, "validate_public_url", lambda u: "https://example.com")
    monkeypatch.setattr(main_module.runs, "start_run", lambda **kwargs: "fake-run-id")
    resp = client.post("/api/adhoc/run", json={"url": "example.com"})
    assert resp.status_code == 200
    assert resp.json() == {"run_id": "fake-run-id"}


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_main_api.py -v`
Expected: FAIL — 404 on all new `/api/adhoc/*` calls (routes don't exist yet)

- [ ] **Step 3: Write the implementation**

In `web/backend/runs.py`, change the `start_run` signature and command-building from:

```python
def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None, domain: str | None = None) -> str:
    run_id = str(uuid.uuid4())
    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise RuntimeError("A run is already in progress")
        _jobs[run_id] = {
            "process": None,
            "status": "running",
            "log_lines": [],
            "started_at": time.time(),
            "exit_code": None,
        }

    command = [sys.executable, "run_audit.py", "--sites", sites_path, "--out", out_dir]
    if domain:
        command += ["--domain", domain]
```

to:

```python
def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None, domain: str | None = None, adhoc_url: str | None = None) -> str:
    run_id = str(uuid.uuid4())
    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise RuntimeError("A run is already in progress")
        _jobs[run_id] = {
            "process": None,
            "status": "running",
            "log_lines": [],
            "started_at": time.time(),
            "exit_code": None,
        }

    command = [sys.executable, "run_audit.py", "--sites", sites_path, "--out", out_dir]
    if domain:
        command += ["--domain", domain]
    if adhoc_url:
        command += ["--adhoc-url", adhoc_url]
```

(`domain` and `adhoc_url` are mutually exclusive by convention — the route layer only ever
sets one of them; nothing in `start_run` itself needs to enforce that.)

In `web/backend/main.py`, change the imports block from:

```python
from src import dataforseo
from src.db import init_db
from web.backend import db_queries, flowb_config, flowb_queries, runs, schedule_queries, sites_config
from web.backend.scheduler_loop import scheduler_loop
```

to:

```python
from src import dataforseo
from src.db import init_db
from src.url_validation import validate_public_url
from web.backend import db_queries, flowb_config, flowb_queries, runs, schedule_queries, sites_config
from web.backend.scheduler_loop import scheduler_loop
```

Add this `BaseModel` and these two routes right after the existing `/api/runs/{run_id}/stream`
route and before the `class ScheduleUpdate(BaseModel):` block:

```python
class AdhocRunRequest(BaseModel):
    url: str


@app.post("/api/adhoc/run")
def api_adhoc_run(body: AdhocRunRequest):
    try:
        validated_url = validate_public_url(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        run_id = runs.start_run(sites_path=SITES_CONFIG_PATH, out_dir="reports", cwd=REPO_ROOT, adhoc_url=validated_url)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"run_id": run_id}


@app.get("/api/adhoc/history")
def api_adhoc_history():
    return db_queries.list_adhoc_history(DB_PATH)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_main_api.py -v`
Expected: all passed (existing tests + 5 new)

- [ ] **Step 5: Commit**

```bash
git add web/backend/runs.py web/backend/main.py tests/test_main_api.py
git commit -m "Add POST /api/adhoc/run and GET /api/adhoc/history routes"
```

---

### Task 6: Frontend API client

**Files:**
- Modify: `web/frontend/src/api.ts`

**Interfaces:**
- Consumes: `POST /api/adhoc/run`, `GET /api/adhoc/history` (Task 5).
- Produces: `AdhocRun` type, `startAdhocRun`, `getAdhocHistory` — consumed by Task 8.

- [ ] **Step 1: Append to `web/frontend/src/api.ts`**

```typescript
export interface AdhocRun {
  id: number
  domain: string
  url: string
  run_timestamp: string
  report: Record<string, any>
}

export function getAdhocHistory(): Promise<AdhocRun[]> {
  return getJSON('/api/adhoc/history')
}

export async function startAdhocRun(url: string): Promise<{ run_id: string }> {
  const resp = await fetch('/api/adhoc/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `start ad-hoc run failed: ${resp.status}`)
  }
  return resp.json()
}
```

- [ ] **Step 2: Verify it compiles**

Run: `cd web/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 3: Commit**

```bash
git add web/frontend/src/api.ts
git commit -m "Add ad-hoc scoring API client functions and types"
```

---

### Task 7: Extract `ReportSections` from `SiteDetail.tsx`

**Files:**
- Create: `web/frontend/src/components/ReportSections.tsx`
- Modify: `web/frontend/src/pages/SiteDetail.tsx`

**Interfaces:**
- Produces: `ReportSections({ report: Record<string, any> })` — renders the score-badges
  grid plus the SEO / Broken Links / AI Crawler Readiness / Policy / Core Web Vitals /
  Search Console `Card` sections. Consumed by both `SiteDetail.tsx` (this task) and Task 8's
  new `ScoreSite.tsx`.

**Note on scope:** this extraction moves the "Score Trend" chart from its current position
(right after the score-badges grid) to the END of `SiteDetail.tsx`'s page (after all the
`ReportSections` content) — a deliberate, small reordering so `ReportSections` can be one
clean, contiguous, fully-reusable block rather than threading a chart-insertion slot through
it for a single call site. No content is removed; every section still renders, just Score
Trend moves later on the page.

- [ ] **Step 1: Create `web/frontend/src/components/ReportSections.tsx`**

```tsx
import Badge from './Badge'
import Card from './Card'

interface Props {
  report: Record<string, any>
}

export default function ReportSections({ report }: Props) {
  return (
    <>
      <Card>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Performance</span><Badge value={report.performance} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">SEO</span><Badge value={report.seo} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">AI Readiness</span><Badge value={report.ai_readiness} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">UI/UX</span><Badge value={report.ui_ux} /></div>
          <div className="flex flex-col items-start gap-1"><span className="text-xs text-slate-500">Policy</span><Badge value={report.policy} /></div>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">SEO</h2>
        <div className="space-y-1 text-sm text-slate-700">
          <p>Title: {report.seo_data?.title || <em className="text-slate-400">missing</em>}</p>
          <p>Meta description: {report.seo_data?.meta_description || <em className="text-slate-400">missing</em>}</p>
          <p>Canonical: {report.seo_data?.canonical || <em className="text-slate-400">missing</em>}</p>
          <p>Word count: {report.seo_data?.word_count}</p>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Broken Links ({report.broken_links?.length ?? 0})</h2>
        {report.broken_links?.length ? (
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
            {report.broken_links.map((link: any) => (
              <li key={link.url}>{link.url} — {link.status ?? link.error}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm italic text-slate-400">No broken links found.</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">AI Crawler Readiness</h2>
        <p className="mb-3 text-sm text-slate-700">JS shell: {report.ai_result?.js_shell?.is_js_shell ? 'Yes ⚠️' : 'No'}</p>
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
              <tr><th className="px-3 py-2 text-left">Crawler</th><th className="px-3 py-2 text-left">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {Object.entries(report.ai_result?.robots ?? {}).map(([agent, status]) => (
                <tr key={agent} className="hover:bg-slate-50">
                  <td className="px-3 py-2">{agent}</td>
                  <td className="px-3 py-2">{status as string}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Policy</h2>
        {report.policy_matches?.length ? (
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-700">
            {report.policy_matches.map((m: any, i: number) => (
              <li key={i}>"{m.term}": {m.context}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm italic text-slate-400">No banned terms found.</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Core Web Vitals</h2>
        {report.perf_result ? (
          <pre className="overflow-x-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{JSON.stringify(report.perf_result, null, 2)}</pre>
        ) : (
          <p className="text-sm italic text-slate-400">Not configured (no PAGESPEED_API_KEY).</p>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Search Console</h2>
        {report.gsc_result ? (
          <div className="space-y-1 text-sm text-slate-700">
            <p>Clicks (90d): {report.gsc_result.clicks}</p>
            <p>Impressions (90d): {report.gsc_result.impressions}</p>
          </div>
        ) : (
          <p className="text-sm italic text-slate-400">Not configured (no credentials.json).</p>
        )}
      </Card>
    </>
  )
}
```

Note: the AI Crawler Readiness table wrapper gets `bg-white` added (it didn't have it
before) — matching the fix the UI-overhaul branch's final review applied to the other two
pages whose tables lacked it (SiteAudit, Schedule). This table already lived inside a `Card`
(which provides `bg-white`), so it wasn't actually broken before, but adding it here makes
every table wrapper in the codebase consistent, since `ReportSections` is now a shared
component other future pages might reuse without a `Card` wrapper by mistake.

- [ ] **Step 2: Replace the full contents of `web/frontend/src/pages/SiteDetail.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getSiteDetail, SiteDetail as SiteDetailType } from '../api'
import ReportSections from '../components/ReportSections'
import TrendChart from '../components/TrendChart'
import Card from '../components/Card'

export default function SiteDetail() {
  const { domain } = useParams<{ domain: string }>()
  const [detail, setDetail] = useState<SiteDetailType | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!domain) return
    setDetail(null)
    setError(null)
    getSiteDetail(domain).then(setDetail).catch((e) => setError(e.message))
  }, [domain])

  if (error) return <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
  if (detail === null) return <p className="text-sm text-slate-500">Loading…</p>

  const report = detail.report

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{domain}</h1>
        <p className="text-sm text-slate-400">Last run: {detail.run_timestamp}</p>
      </div>

      <ReportSections report={report} />

      <Card>
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Score Trend</h2>
        <TrendChart history={detail.history} />
      </Card>
    </div>
  )
}
```

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/components/ReportSections.tsx web/frontend/src/pages/SiteDetail.tsx
git commit -m "Extract ReportSections from SiteDetail for reuse by ad-hoc scoring page"
```

---

### Task 8: "Score a Site" page + nav link

**Files:**
- Create: `web/frontend/src/pages/ScoreSite.tsx`
- Modify: `web/frontend/src/App.tsx`

**Interfaces:**
- Consumes: `startAdhocRun`, `getAdhocHistory`, `AdhocRun` (Task 6), `streamRun` (existing),
  `ReportSections` (Task 7), `Button`, `Card`, `PageHeader`, `Badge` (existing, from the UI
  overhaul branch).

- [ ] **Step 1: Create `web/frontend/src/pages/ScoreSite.tsx`**

```tsx
import { useEffect, useRef, useState } from 'react'
import { AdhocRun, getAdhocHistory, startAdhocRun, streamRun } from '../api'
import Badge from '../components/Badge'
import Button from '../components/Button'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'
import ReportSections from '../components/ReportSections'

export default function ScoreSite() {
  const [url, setUrl] = useState('')
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error' | 'disconnected'>('idle')
  const [logLines, setLogLines] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [history, setHistory] = useState<AdhocRun[] | null>(null)
  const [selected, setSelected] = useState<AdhocRun | null>(null)
  const cleanupRef = useRef<(() => void) | null>(null)

  function loadHistory() {
    getAdhocHistory().then((runs) => {
      setHistory(runs)
      if (runs.length > 0) setSelected(runs[0])
    }).catch((e) => setError(e.message))
  }

  useEffect(() => {
    loadHistory()
    return () => cleanupRef.current?.()
  }, [])

  async function handleScore() {
    setError(null)
    setLogLines([])
    setStatus('running')
    try {
      const { run_id } = await startAdhocRun(url)
      cleanupRef.current = streamRun(
        run_id,
        (line) => setLogLines((prev) => [...prev, line]),
        (exitCode) => {
          setStatus(exitCode === 0 ? 'done' : 'error')
          if (exitCode === 0) loadHistory()
        },
        () => setStatus('disconnected'),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setStatus('error')
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Score a Site" />

      <Card>
        <div className="flex gap-3">
          <input
            type="text"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="example.com"
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          />
          <Button onClick={handleScore} disabled={status === 'running' || !url.trim()}>
            {status === 'running' ? 'Scoring…' : 'Score'}
          </Button>
        </div>
        {error && <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
        {logLines.length > 0 && (
          <pre className="mt-3 max-h-52 overflow-y-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
            {logLines.join('\n')}
          </pre>
        )}
        {status === 'error' && !error && (
          <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">Run failed — check the log above.</p>
        )}
        {status === 'disconnected' && (
          <p className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
            Log stream disconnected — the run may still be in progress; reload to check history.
          </p>
        )}
      </Card>

      {selected && (
        <div className="space-y-6">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">{selected.domain}</h2>
            <p className="text-sm text-slate-400">Scored: {selected.run_timestamp}</p>
          </div>
          <ReportSections report={selected.report} />
        </div>
      )}

      {history && history.length > 1 && (
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Recently scored</h2>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left">Domain</th>
                  <th className="px-3 py-2 text-left">Scored</th>
                  <th className="px-3 py-2 text-left">SEO</th>
                  <th className="px-3 py-2 text-left">AI Readiness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {history.map((run) => (
                  <tr
                    key={run.id}
                    className="cursor-pointer hover:bg-slate-50"
                    onClick={() => setSelected(run)}
                  >
                    <td className="px-3 py-2">{run.domain}</td>
                    <td className="px-3 py-2 text-slate-500">{run.run_timestamp}</td>
                    <td className="px-3 py-2"><Badge value={run.report.seo} /></td>
                    <td className="px-3 py-2"><Badge value={run.report.ai_readiness} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
```

- [ ] **Step 2: Replace the full contents of `web/frontend/src/App.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import ScoreSite from './pages/ScoreSite'
import { getFlowBStatus } from './api'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
  }`

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-slate-50">
        <nav className="flex w-56 flex-col gap-1 bg-slate-900 p-4">
          <h1 className="mb-6 px-3 text-lg font-semibold text-white">SEO Audit</h1>
          <NavLink to="/" end className={navLinkClass}>Overview</NavLink>
          <NavLink to="/audit" className={navLinkClass}>Site Audit</NavLink>
          <NavLink to="/trends" className={navLinkClass}>Trends</NavLink>
          <NavLink to="/schedule" className={navLinkClass}>Schedule</NavLink>
          <NavLink to="/score" className={navLinkClass}>Score a Site</NavLink>
          {flowBEnabled && <NavLink to="/competitive" className={navLinkClass}>Competitive</NavLink>}
        </nav>
        <main className="flex-1 overflow-x-auto p-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/score" element={<ScoreSite />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
```

- [ ] **Step 3: Verify the build succeeds**

Run: `cd web/frontend && npm run build`

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/pages/ScoreSite.tsx web/frontend/src/App.tsx
git commit -m "Add Score a Site page and nav link"
```

---

### Task 9: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Ad-hoc website scoring" section**

Add after the existing "## Competitive data (Flow B, optional)" section:

```markdown
## Ad-hoc website scoring

The web dashboard's "Score a Site" page runs the same full audit as your configured
sites — multi-page crawl, SEO/AI-readiness/UI-UX/policy scoring, PageSpeed and Search
Console checks where configured — against any URL you type in, without adding it to
`config/sites.yaml` first. Results are saved separately from your configured sites'
history (a small "recently scored" list on the page itself) and never appear on
Overview, Trends, or the static `dashboard.html` — they're a one-off lookup tool, not
tracked over time.

Only `http`/`https` URLs are accepted, and the target's resolved IP is checked against
private/loopback/link-local/reserved ranges before any request is made (basic SSRF
protection, since this feature fetches whatever URL you give it). Like the "Run Audit"
button, only one audit — scheduled, manual, or ad-hoc — can run at a time.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document ad-hoc website scoring"
```

---

### Task 10: Live smoke test

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (all prior sub-project tests + all ad-hoc-scoring tests from
Tasks 1-5)

- [ ] **Step 2: Build the frontend**

Run: `cd web/frontend && npm run build`
Expected: build succeeds

- [ ] **Step 3: Start the backend**

```bash
source venv/bin/activate
nohup uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 > /tmp/adhoc_smoke.log 2>&1 &
sleep 2
```

- [ ] **Step 4: Verify the SSRF guard rejects a private-network target live**

```bash
curl -s -X POST http://127.0.0.1:8000/api/adhoc/run -H "Content-Type: application/json" -d '{"url": "http://127.0.0.1"}'
# Expect: 400, a JSON body whose "detail" mentions "internal/private"
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/api/adhoc/run -H "Content-Type: application/json" -d '{"url": "ftp://example.com"}'
# Expect: 400
```

- [ ] **Step 5: Run a real ad-hoc audit against a small, stable public site**

Use `https://example.com` — a minimal, single-page, always-available site, so this
exercises a genuine live crawl + Playwright render + scoring pipeline without hammering any
of this project's own configured sites or an arbitrary third party.

```bash
RUN_ID=$(curl -s -X POST http://127.0.0.1:8000/api/adhoc/run -H "Content-Type: application/json" -d '{"url": "example.com"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
echo "run_id: $RUN_ID"
curl -s -N "http://127.0.0.1:8000/api/runs/$RUN_ID/stream" --max-time 60
```

Confirm the stream ends with a `done` event and exit code `0`. Then:

```bash
curl -s http://127.0.0.1:8000/api/adhoc/history | python3 -m json.tool
```

Confirm one entry for `example.com` with real (non-null) `seo`/`ai_readiness` scores in its
`report`.

- [ ] **Step 6: Confirm no cross-contamination**

```bash
curl -s http://127.0.0.1:8000/api/sites | python3 -c "import sys,json; data=json.load(sys.stdin); assert not any(s['domain']=='example.com' for s in data), 'ad-hoc leaked into configured sites!'; print('OK: example.com not in /api/sites')"
```

- [ ] **Step 7: Open `/score` in a browser (or via Playwright, following the pattern from
the UI-overhaul branch's Task 10) and visually confirm**: the page renders the input +
button, the history table (if any prior entries exist), and clicking a history row swaps
the displayed report — no console errors.

- [ ] **Step 8: Stop the server**

```bash
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

- [ ] **Step 9: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
