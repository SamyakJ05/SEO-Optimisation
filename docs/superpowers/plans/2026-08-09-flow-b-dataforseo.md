# Flow B (DataForSEO Competitive Data) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add paid competitive data (rank tracking, keyword gap, backlinks) via the
DataForSEO API, fully wired but harmlessly inert until real credentials exist.

**Architecture:** A `src/dataforseo.py` client (three best-effort fetch functions + a cost
estimator) sits behind a single feature gate (`web/backend/flowb_config.is_flow_b_enabled()`)
checked by every new FastAPI route and by the frontend before rendering anything. Results
persist as append-only snapshot rows in three new SQLite tables, read back via
`web/backend/flowb_queries.py`. A new `/competitive` page drives it: estimate cost, confirm,
run, display. No scheduler integration, no CLI entrypoint — manual web-triggered only.

**Tech Stack:** Python 3.11+, `requests` (already a dependency), FastAPI, SQLite, React/TS
— no new dependencies.

## Global Constraints

- Feature gate is a single source of truth: `web/backend/flowb_config.is_flow_b_enabled()`
  returns `True` only if `DATAFORSEO_ENABLED` is `"true"`/`"1"` (case-insensitive) AND both
  `DATAFORSEO_LOGIN` and `DATAFORSEO_PASSWORD` are non-empty. Every route and the frontend
  defer to this one check — no duplicated gate logic anywhere else.
- No live network calls and no live DataForSEO credentials in any automated test. Every
  `requests.post` call in `src/dataforseo.py` is mocked in its tests; every Flow B API route
  test mocks `src.dataforseo`'s functions via `web.backend.main.dataforseo`.
- `config/sites.yaml` gains two **optional** per-site fields, `target_keywords` and
  `competitors`. Read via `site.get("target_keywords", [])` / `site.get("competitors", [])`
  — existing site entries in the file need zero edits to keep working exactly as they do
  today.
- All new SQLite connections use `sqlite3.connect(db_path, timeout=10)`, matching every
  existing query module (`schedule_queries.py`, `db_queries.py`, `db.py`).
- No scheduler integration. No CLI flag. Manual web trigger only, per the design spec's
  explicit cost-control decision.
- DataForSEO per-call cost constants in `src/dataforseo.py` are approximate placeholders
  (documented in a module comment) — correct in that one place once real account pricing is
  known. Endpoint paths and response-envelope shapes there are DataForSEO's documented v3
  REST conventions, never exercised against a live account — flag for verification once
  credentials exist, but this does not block shipping (everything is mocked-and-tested, and
  the feature stays disabled until then).

---

### Task 1: DataForSEO client + cost estimator

**Files:**
- Create: `src/dataforseo.py`
- Test: `tests/test_dataforseo.py`

**Interfaces:**
- Produces: `fetch_rank_tracking(domain: str, keywords: list[str], login: str, password: str) -> list[dict] | None`
  — each dict `{"keyword": str, "position": int | None}`. Empty `keywords` → `[]`. Returns
  `None` only if every keyword's API call failed.
- Produces: `fetch_keyword_gap(domain: str, competitors: list[str], login: str, password: str) -> list[dict] | None`
  — each dict `{"competitor_domain": str, "keyword": str, "competitor_position": int}`.
  Empty `competitors` → `[]`. Returns `None` only if every competitor's API call failed.
- Produces: `fetch_backlinks_summary(domain: str, login: str, password: str) -> dict | None`
  — `{"referring_domains": int, "total_backlinks": int}` or `None` on failure.
- Produces: `estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) -> float`
  — pure function, no I/O.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_dataforseo.py
from unittest.mock import MagicMock, patch

import pytest

from src.dataforseo import (
    estimate_flow_b_cost,
    fetch_backlinks_summary,
    fetch_keyword_gap,
    fetch_rank_tracking,
)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("src.dataforseo.time.sleep", lambda *_: None)


def _mock_response(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.text = str(json_data)
    return resp


def test_fetch_rank_tracking_empty_keywords_returns_empty_list():
    assert fetch_rank_tracking("example.com", [], "user", "pass") == []


def test_fetch_rank_tracking_finds_domain_position():
    serp_response = {"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "other.com", "rank_absolute": 1},
        {"type": "organic", "domain": "example.com", "rank_absolute": 4},
    ]}]}]}
    with patch("src.dataforseo.requests.post", return_value=_mock_response(serp_response)) as mock_post:
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 4}]
    assert mock_post.call_args.kwargs["auth"] == ("user", "pass")


def test_fetch_rank_tracking_not_found_gives_none_position():
    serp_response = {"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "other.com", "rank_absolute": 1},
    ]}]}]}
    with patch("src.dataforseo.requests.post", return_value=_mock_response(serp_response)):
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": None}]


def test_fetch_rank_tracking_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_rank_tracking("example.com", ["widgets", "gadgets"], "user", "pass")

    assert result is None


def test_fetch_rank_tracking_partial_failure_keeps_succeeded_entries():
    ok_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "example.com", "rank_absolute": 2},
    ]}]}]})
    fail_response = _mock_response({}, status_code=500)

    with patch("src.dataforseo.requests.post", side_effect=[ok_response, fail_response, fail_response, fail_response]):
        result = fetch_rank_tracking("example.com", ["widgets", "gadgets"], "user", "pass")

    assert result == [
        {"keyword": "widgets", "position": 2},
        {"keyword": "gadgets", "position": None},
    ]


def test_fetch_rank_tracking_retries_on_5xx_then_succeeds():
    ok_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "example.com", "rank_absolute": 1},
    ]}]}]})
    fail_response = _mock_response({}, status_code=503)

    with patch("src.dataforseo.requests.post", side_effect=[fail_response, ok_response]) as mock_post:
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 1}]
    assert mock_post.call_count == 2


def test_fetch_keyword_gap_empty_competitors_returns_empty_list():
    assert fetch_keyword_gap("example.com", [], "user", "pass") == []


def test_fetch_keyword_gap_returns_keywords_competitor_ranks_for_but_domain_does_not():
    gap_response = _mock_response({"tasks": [{"result": [{"items": [
        {"keyword": "widgets", "first_domain_serp_element": {"rank_group": 3}, "second_domain_serp_element": None},
        {"keyword": "gadgets", "first_domain_serp_element": {"rank_group": 5}, "second_domain_serp_element": {"rank_group": 2}},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=gap_response):
        result = fetch_keyword_gap("example.com", ["competitor.com"], "user", "pass")

    assert result == [{"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}]


def test_fetch_keyword_gap_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_keyword_gap("example.com", ["competitor.com"], "user", "pass")

    assert result is None


def test_fetch_backlinks_summary_success():
    summary_response = _mock_response({"tasks": [{"result": [
        {"referring_domains": 120, "backlinks": 4300},
    ]}]})
    with patch("src.dataforseo.requests.post", return_value=summary_response):
        result = fetch_backlinks_summary("example.com", "user", "pass")

    assert result == {"referring_domains": 120, "total_backlinks": 4300}


def test_fetch_backlinks_summary_failure_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_backlinks_summary("example.com", "user", "pass")

    assert result is None


def test_estimate_flow_b_cost_combines_keyword_and_competitor_counts():
    cost = estimate_flow_b_cost(["a", "b", "c"], ["comp1"])
    assert cost == pytest.approx(3 * 0.006 + 1 * 0.02 + 0.02)


def test_estimate_flow_b_cost_zero_keywords_and_competitors_is_just_backlinks_cost():
    assert estimate_flow_b_cost([], []) == pytest.approx(0.02)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dataforseo.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.dataforseo'`

- [ ] **Step 3: Write the implementation**

```python
# src/dataforseo.py
"""DataForSEO v3 API client -- rank tracking, keyword gap, backlinks. Best-effort:
returns None on total failure rather than raising, so one failed data type never
aborts the rest of a Flow B run (same contract as src/performance.py).

Endpoint paths and response shapes below follow DataForSEO's documented v3 REST
conventions but were never exercised against a live account -- verify against
real responses once DATAFORSEO_LOGIN/PASSWORD are set, before relying on the
parsed output. The per-call cost constants are approximate placeholders for the
same reason; correct them here once real account pricing is known.
"""
import logging
import time

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.dataforseo.com/v3"
MAX_RETRIES = 3
LOCATION_CODE_US = 2840
LANGUAGE_CODE_EN = "en"

RANK_TRACKING_COST_PER_KEYWORD = 0.006
KEYWORD_GAP_COST_PER_COMPETITOR = 0.02
BACKLINKS_SUMMARY_COST = 0.02


def _post(endpoint: str, payload: list[dict], login: str, password: str) -> dict | None:
    url = f"{API_BASE}/{endpoint}"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, json=payload, auth=(login, password), timeout=30)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                backoff = 2 ** attempt
                logger.warning("DataForSEO %s returned %s, retrying in %ss", endpoint, resp.status_code, backoff)
                time.sleep(backoff)
                continue
            logger.warning("DataForSEO %s failed with status %s: %s", endpoint, resp.status_code, resp.text[:200])
            return None
        except requests.RequestException as exc:
            logger.warning("DataForSEO %s request error (attempt %s): %s", endpoint, attempt, exc)
            time.sleep(2 ** attempt)
    return None


def _first_task_result(response: dict | None) -> list[dict] | None:
    if not response:
        return None
    tasks = response.get("tasks") or []
    if not tasks:
        return None
    result = tasks[0].get("result")
    return result if result else None


def fetch_rank_tracking(domain: str, keywords: list[str], login: str, password: str) -> list[dict] | None:
    if not keywords:
        return []

    results = []
    any_success = False
    for keyword in keywords:
        response = _post(
            "serp/google/organic/live/advanced",
            [{"keyword": keyword, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN, "device": "desktop"}],
            login, password,
        )
        result = _first_task_result(response)
        if result is None:
            results.append({"keyword": keyword, "position": None})
            continue

        any_success = True
        items = result[0].get("items") or []
        position = None
        for item in items:
            if item.get("type") == "organic" and domain in (item.get("domain") or ""):
                position = item.get("rank_absolute")
                break
        results.append({"keyword": keyword, "position": position})

    return results if any_success else None


def fetch_keyword_gap(domain: str, competitors: list[str], login: str, password: str) -> list[dict] | None:
    if not competitors:
        return []

    results = []
    any_success = False
    for competitor in competitors:
        response = _post(
            "dataforseo_labs/google/domain_intersection/live",
            [{"target1": competitor, "target2": domain, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN}],
            login, password,
        )
        result = _first_task_result(response)
        if result is None:
            continue

        any_success = True
        items = result[0].get("items") or []
        for item in items:
            first = item.get("first_domain_serp_element") or {}
            second = item.get("second_domain_serp_element") or {}
            if first.get("rank_group") is not None and second.get("rank_group") is None:
                results.append({
                    "competitor_domain": competitor,
                    "keyword": item.get("keyword"),
                    "competitor_position": first["rank_group"],
                })

    return results if any_success else None


def fetch_backlinks_summary(domain: str, login: str, password: str) -> dict | None:
    response = _post("backlinks/summary/live", [{"target": domain}], login, password)
    result = _first_task_result(response)
    if result is None:
        return None

    summary = result[0]
    return {
        "referring_domains": summary.get("referring_domains"),
        "total_backlinks": summary.get("backlinks"),
    }


def estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) -> float:
    return round(
        len(target_keywords) * RANK_TRACKING_COST_PER_KEYWORD
        + len(competitors) * KEYWORD_GAP_COST_PER_COMPETITOR
        + BACKLINKS_SUMMARY_COST,
        4,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dataforseo.py -v`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add src/dataforseo.py tests/test_dataforseo.py
git commit -m "Add DataForSEO v3 client (rank tracking, keyword gap, backlinks) and cost estimator"
```

---

### Task 2: Database schema for Flow B tables

**Files:**
- Modify: `src/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Consumes: existing `init_db(db_path: str) -> None` (Task 4/5's `flowb_queries.py` and
  `web/backend/main.py`'s lifespan already call this).
- Produces: three new tables — `keyword_ranks`, `keyword_gaps`, `backlink_snapshots` —
  created as part of `init_db`, same as `site_schedules` was added for the scheduler.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db.py`:

```python
def test_init_db_creates_keyword_ranks_table(tmp_path):
    db_path = str(tmp_path / "test4.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_ranks" in tables


def test_init_db_creates_keyword_gaps_table(tmp_path):
    db_path = str(tmp_path / "test5.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_gaps" in tables


def test_init_db_creates_backlink_snapshots_table(tmp_path):
    db_path = str(tmp_path / "test6.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "backlink_snapshots" in tables
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db.py -v`
Expected: FAIL — `assert "keyword_ranks" in tables` (table doesn't exist yet)

- [ ] **Step 3: Write the implementation**

In `src/db.py`, add these three constants after `SCHEDULES_SCHEMA`:

```python
KEYWORD_RANKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_ranks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    position INTEGER,
    checked_at TEXT NOT NULL
);
"""

KEYWORD_GAPS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    competitor_domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    competitor_position INTEGER NOT NULL,
    checked_at TEXT NOT NULL
);
"""

BACKLINK_SNAPSHOTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS backlink_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    referring_domains INTEGER,
    total_backlinks INTEGER,
    checked_at TEXT NOT NULL
);
"""
```

And update `init_db` (each schema needs its own `.execute()` call — sqlite3 doesn't run
multi-statement strings via `.execute()`, same reason `SCHEMA` and `SCHEDULES_SCHEMA` are
separate calls already):

```python
def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(SCHEMA)
        conn.execute(SCHEDULES_SCHEMA)
        conn.execute(KEYWORD_RANKS_SCHEMA)
        conn.execute(KEYWORD_GAPS_SCHEMA)
        conn.execute(BACKLINK_SNAPSHOTS_SCHEMA)
        # Must run before any DML on this connection -- PRAGMA journal_mode
        # can't change mid-transaction, so it stays first if this function grows later.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
    finally:
        conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db.py -v`
Expected: 6 passed (3 existing + 3 new)

- [ ] **Step 5: Commit**

```bash
git add src/db.py tests/test_db.py
git commit -m "Add keyword_ranks, keyword_gaps, backlink_snapshots tables for Flow B"
```

---

### Task 3: Flow B feature gate

**Files:**
- Create: `web/backend/flowb_config.py`
- Test: `tests/test_flowb_config.py`

**Interfaces:**
- Produces: `is_flow_b_enabled() -> bool`, `get_credentials() -> tuple[str, str]` (login,
  password). Both read `os.environ` directly, no caching, no arguments — every caller
  (routes, later tasks) calls these fresh each time so a changed env var takes effect
  without a code change (only a process restart, same as every other env-configured value
  in this codebase, e.g. `PAGESPEED_API_KEY`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_flowb_config.py
from web.backend.flowb_config import get_credentials, is_flow_b_enabled


def _clear(monkeypatch):
    for var in ("DATAFORSEO_ENABLED", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"):
        monkeypatch.delenv(var, raising=False)


def test_disabled_when_no_env_vars_set(monkeypatch):
    _clear(monkeypatch)
    assert is_flow_b_enabled() is False


def test_disabled_when_flag_true_but_no_credentials(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    assert is_flow_b_enabled() is False


def test_disabled_when_credentials_set_but_flag_false(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is False


def test_enabled_when_flag_true_and_both_credentials_set(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "true")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is True


def test_enabled_flag_accepts_1_as_truthy(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_ENABLED", "1")
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert is_flow_b_enabled() is True


def test_get_credentials_returns_env_values(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("DATAFORSEO_LOGIN", "user")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "pass")
    assert get_credentials() == ("user", "pass")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_flowb_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.flowb_config'`

- [ ] **Step 3: Write the implementation**

```python
# web/backend/flowb_config.py
"""Feature gate for the DataForSEO (Flow B) integration. Disabled until
DATAFORSEO_ENABLED and both credential env vars are set -- this is the single
source of truth every Flow B route and the frontend defer to."""
import os


def is_flow_b_enabled() -> bool:
    enabled_flag = os.environ.get("DATAFORSEO_ENABLED", "").lower() in ("true", "1")
    login = os.environ.get("DATAFORSEO_LOGIN", "")
    password = os.environ.get("DATAFORSEO_PASSWORD", "")
    return enabled_flag and bool(login) and bool(password)


def get_credentials() -> tuple[str, str]:
    return os.environ.get("DATAFORSEO_LOGIN", ""), os.environ.get("DATAFORSEO_PASSWORD", "")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_flowb_config.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add web/backend/flowb_config.py tests/test_flowb_config.py
git commit -m "Add Flow B feature gate (DATAFORSEO_ENABLED + credential env vars)"
```

---

### Task 4: Flow B persistence + latest-snapshot reads

**Files:**
- Create: `web/backend/flowb_queries.py`
- Test: `tests/test_flowb_queries.py`

**Interfaces:**
- Consumes: `keyword_ranks`/`keyword_gaps`/`backlink_snapshots` tables from Task 2.
- Produces: `persist_rank_tracking(db_path, domain, results, checked_at) -> None`,
  `persist_keyword_gap(db_path, domain, results, checked_at) -> None`,
  `persist_backlinks_summary(db_path, domain, summary, checked_at) -> None`,
  `get_latest_snapshot(db_path, domain) -> dict` — shape
  `{"rank_tracking": list[dict] | None, "keyword_gap": list[dict] | None,
  "backlinks": dict | None, "last_checked_at": str | None}`. `results`/`summary` are the
  exact shapes `src/dataforseo.py`'s fetch functions return (Task 1).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_flowb_queries.py
import pytest

from src.db import init_db
from web.backend.flowb_queries import (
    get_latest_snapshot,
    persist_backlinks_summary,
    persist_keyword_gap,
    persist_rank_tracking,
)


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


def test_get_latest_snapshot_empty_when_nothing_persisted(db_path):
    snapshot = get_latest_snapshot(db_path, "example.com")
    assert snapshot == {"rank_tracking": None, "keyword_gap": None, "backlinks": None, "last_checked_at": None}


def test_persist_and_read_rank_tracking(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "widgets", "position": 3}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] == [{"keyword": "widgets", "position": 3}]
    assert snapshot["last_checked_at"] == "2026-08-09T10:00:00"


def test_persist_and_read_keyword_gap(db_path):
    persist_keyword_gap(
        db_path, "example.com",
        [{"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_gap"] == [
        {"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}
    ]


def test_persist_and_read_backlinks_summary(db_path):
    persist_backlinks_summary(db_path, "example.com", {"referring_domains": 10, "total_backlinks": 200}, "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["backlinks"] == {"referring_domains": 10, "total_backlinks": 200, "checked_at": "2026-08-09T10:00:00"}


def test_get_latest_snapshot_only_returns_most_recent_run(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "old", "position": 9}], "2026-08-01T10:00:00")
    persist_rank_tracking(db_path, "example.com", [{"keyword": "new", "position": 1}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] == [{"keyword": "new", "position": 1}]


def test_get_latest_snapshot_scoped_to_domain(db_path):
    persist_rank_tracking(db_path, "other.com", [{"keyword": "widgets", "position": 3}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_flowb_queries.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.flowb_queries'`

- [ ] **Step 3: Write the implementation**

```python
# web/backend/flowb_queries.py
"""Persistence + latest-snapshot reads for Flow B (DataForSEO) competitive data.
Each persist_* call writes one append-only run's worth of rows, all stamped with
the same checked_at -- get_latest_snapshot groups by that timestamp to return
exactly one run's results per data type, not a flattened mix of runs."""
import sqlite3


def persist_rank_tracking(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_ranks (domain, keyword, position, checked_at) VALUES (?, ?, ?, ?)",
            [(domain, r["keyword"], r["position"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()


def persist_keyword_gap(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_gaps (domain, competitor_domain, keyword, competitor_position, checked_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [(domain, r["competitor_domain"], r["keyword"], r["competitor_position"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()


def persist_backlinks_summary(db_path: str, domain: str, summary: dict, checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            "INSERT INTO backlink_snapshots (domain, referring_domains, total_backlinks, checked_at) "
            "VALUES (?, ?, ?, ?)",
            (domain, summary.get("referring_domains"), summary.get("total_backlinks"), checked_at),
        )
        conn.commit()
    finally:
        conn.close()


def get_latest_snapshot(db_path: str, domain: str) -> dict:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        latest_rank_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_ranks WHERE domain = ?", (domain,)
        ).fetchone()[0]
        rank_tracking = None
        if latest_rank_check is not None:
            rows = conn.execute(
                "SELECT keyword, position FROM keyword_ranks WHERE domain = ? AND checked_at = ?",
                (domain, latest_rank_check),
            ).fetchall()
            rank_tracking = [dict(row) for row in rows]

        latest_gap_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_gaps WHERE domain = ?", (domain,)
        ).fetchone()[0]
        keyword_gap = None
        if latest_gap_check is not None:
            rows = conn.execute(
                "SELECT competitor_domain, keyword, competitor_position FROM keyword_gaps "
                "WHERE domain = ? AND checked_at = ?",
                (domain, latest_gap_check),
            ).fetchall()
            keyword_gap = [dict(row) for row in rows]

        backlinks_row = conn.execute(
            "SELECT referring_domains, total_backlinks, checked_at FROM backlink_snapshots "
            "WHERE domain = ? ORDER BY checked_at DESC LIMIT 1",
            (domain,),
        ).fetchone()
        backlinks = dict(backlinks_row) if backlinks_row else None

        return {
            "rank_tracking": rank_tracking,
            "keyword_gap": keyword_gap,
            "backlinks": backlinks,
            "last_checked_at": latest_rank_check or latest_gap_check or (backlinks["checked_at"] if backlinks else None),
        }
    finally:
        conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_flowb_queries.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add web/backend/flowb_queries.py tests/test_flowb_queries.py
git commit -m "Add Flow B persistence and latest-snapshot query functions"
```

---

### Task 5: Flow B API routes

**Files:**
- Modify: `web/backend/main.py`
- Test: `tests/test_main_api.py`

**Interfaces:**
- Consumes: `flowb_config.is_flow_b_enabled()`/`get_credentials()` (Task 3),
  `dataforseo.fetch_rank_tracking`/`fetch_keyword_gap`/`fetch_backlinks_summary`/
  `estimate_flow_b_cost` (Task 1), `flowb_queries.persist_*`/`get_latest_snapshot` (Task 4),
  `sites_config.load_sites_config` (existing).
- Produces: `GET /api/flow-b/status`, `GET /api/flow-b/estimate/{domain}`,
  `POST /api/flow-b/run/{domain}`, `GET /api/flow-b/history/{domain}` — exact response
  shapes below, consumed by Task 6's frontend API client.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_main_api.py` (uses the existing `temp_env` fixture, which seeds
`example.com` with no `target_keywords`/`competitors`, so those default to empty lists):

```python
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

    history = client.get("/api/flow-b/history/example.com").json()
    assert history["rank_tracking"] == [{"keyword": "widgets", "position": 2}]
    assert history["backlinks"]["referring_domains"] == 5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_main_api.py -v`
Expected: FAIL — `404` on all new `/api/flow-b/*` calls (routes don't exist yet)

- [ ] **Step 3: Write the implementation**

In `web/backend/main.py`, change the imports block to:

```python
"""FastAPI app: JSON API + SSE run-trigger + static frontend serving."""
import asyncio
import contextlib
import datetime
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src import dataforseo
from src.db import init_db
from web.backend import db_queries, flowb_config, flowb_queries, runs, schedule_queries, sites_config
from web.backend.scheduler_loop import scheduler_loop
```

Add this helper and these four routes, placed after the existing `/api/schedules` routes
and before the `_frontend_dist`/catch-all section:

```python
def _find_configured_site(domain: str) -> dict | None:
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return next((s for s in sites if s["domain"] == domain), None)


class FlowBRunRequest(BaseModel):
    confirm: bool


@app.get("/api/flow-b/status")
def api_flow_b_status():
    return {"enabled": flowb_config.is_flow_b_enabled()}


@app.get("/api/flow-b/estimate/{domain}")
def api_flow_b_estimate(domain: str):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    site = _find_configured_site(domain)
    if site is None:
        raise HTTPException(status_code=404, detail="Unknown domain")
    target_keywords = site.get("target_keywords", [])
    competitors = site.get("competitors", [])
    return {
        "estimated_cost_usd": dataforseo.estimate_flow_b_cost(target_keywords, competitors),
        "keyword_count": len(target_keywords),
        "competitor_count": len(competitors),
    }


@app.post("/api/flow-b/run/{domain}")
def api_flow_b_run(domain: str, body: FlowBRunRequest):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    site = _find_configured_site(domain)
    if site is None:
        raise HTTPException(status_code=404, detail="Unknown domain")
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm must be true to run a paid Flow B check")

    login, password = flowb_config.get_credentials()
    checked_at = datetime.datetime.now().isoformat(timespec="seconds")

    rank_tracking = dataforseo.fetch_rank_tracking(domain, site.get("target_keywords", []), login, password)
    if rank_tracking:
        flowb_queries.persist_rank_tracking(DB_PATH, domain, rank_tracking, checked_at)

    keyword_gap = dataforseo.fetch_keyword_gap(domain, site.get("competitors", []), login, password)
    if keyword_gap:
        flowb_queries.persist_keyword_gap(DB_PATH, domain, keyword_gap, checked_at)

    backlinks = dataforseo.fetch_backlinks_summary(domain, login, password)
    if backlinks:
        flowb_queries.persist_backlinks_summary(DB_PATH, domain, backlinks, checked_at)

    return {"rank_tracking": rank_tracking, "keyword_gap": keyword_gap, "backlinks": backlinks}


@app.get("/api/flow-b/history/{domain}")
def api_flow_b_history(domain: str):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    return flowb_queries.get_latest_snapshot(DB_PATH, domain)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_main_api.py -v`
Expected: all passed (existing tests + 11 new)

- [ ] **Step 5: Commit**

```bash
git add web/backend/main.py tests/test_main_api.py
git commit -m "Wire Flow B API routes: status, estimate, run, history"
```

---

### Task 6: Frontend API client for Flow B

**Files:**
- Modify: `web/frontend/src/api.ts`

**Interfaces:**
- Consumes: `GET /api/flow-b/status`, `GET /api/flow-b/estimate/{domain}`,
  `POST /api/flow-b/run/{domain}`, `GET /api/flow-b/history/{domain}` (Task 5).
- Produces: `FlowBStatus`, `FlowBEstimate`, `RankResult`, `KeywordGapResult`,
  `BacklinksSummary`, `FlowBSnapshot` types and `getFlowBStatus`, `getFlowBEstimate`,
  `getFlowBHistory`, `runFlowB` functions — consumed by Task 7's `Competitive.tsx` and
  `App.tsx`.

- [ ] **Step 1: Append to `web/frontend/src/api.ts`**

```typescript
export interface FlowBStatus {
  enabled: boolean
}

export interface FlowBEstimate {
  estimated_cost_usd: number
  keyword_count: number
  competitor_count: number
}

export interface RankResult {
  keyword: string
  position: number | null
}

export interface KeywordGapResult {
  competitor_domain: string
  keyword: string
  competitor_position: number
}

export interface BacklinksSummary {
  referring_domains: number | null
  total_backlinks: number | null
  checked_at?: string
}

export interface FlowBSnapshot {
  rank_tracking: RankResult[] | null
  keyword_gap: KeywordGapResult[] | null
  backlinks: BacklinksSummary | null
  last_checked_at?: string | null
}

export function getFlowBStatus(): Promise<FlowBStatus> {
  return getJSON('/api/flow-b/status')
}

export function getFlowBEstimate(domain: string): Promise<FlowBEstimate> {
  return getJSON(`/api/flow-b/estimate/${encodeURIComponent(domain)}`)
}

export function getFlowBHistory(domain: string): Promise<FlowBSnapshot> {
  return getJSON(`/api/flow-b/history/${encodeURIComponent(domain)}`)
}

export async function runFlowB(domain: string): Promise<FlowBSnapshot> {
  const resp = await fetch(`/api/flow-b/run/${encodeURIComponent(domain)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm: true }),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `run failed: ${resp.status}`)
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
git commit -m "Add Flow B API client functions and types"
```

---

### Task 7: Competitive page + nav gating

**Files:**
- Create: `web/frontend/src/pages/Competitive.tsx`
- Modify: `web/frontend/src/App.tsx`

**Interfaces:**
- Consumes: `getFlowBStatus`, `getFlowBEstimate`, `getFlowBHistory`, `runFlowB` (Task 6),
  `listSites`/`SiteSummary` (existing, from `api.ts`).

- [ ] **Step 1: Create `web/frontend/src/pages/Competitive.tsx`**

```tsx
import { useEffect, useState } from 'react'
import {
  FlowBSnapshot,
  getFlowBEstimate,
  getFlowBHistory,
  getFlowBStatus,
  listSites,
  runFlowB,
  SiteSummary,
} from '../api'

export default function CompetitivePage() {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [sites, setSites] = useState<SiteSummary[]>([])
  const [snapshots, setSnapshots] = useState<Record<string, FlowBSnapshot>>({})
  const [runningDomain, setRunningDomain] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getFlowBStatus().then((s) => setEnabled(s.enabled)).catch(() => setEnabled(false))
  }, [])

  useEffect(() => {
    if (!enabled) return
    listSites().then((list) => {
      setSites(list)
      list.forEach((site) => {
        getFlowBHistory(site.domain)
          .then((snapshot) => setSnapshots((prev) => ({ ...prev, [site.domain]: snapshot })))
          .catch(() => {})
      })
    })
  }, [enabled])

  if (enabled === null) return <p>Loading…</p>

  if (!enabled) {
    return (
      <div>
        <h1>Competitive Data</h1>
        <p className="empty-state">
          Flow B is not configured. Set DATAFORSEO_ENABLED=true and DATAFORSEO_LOGIN /
          DATAFORSEO_PASSWORD in the backend environment, then reload this page.
        </p>
      </div>
    )
  }

  async function handleRun(domain: string) {
    setError(null)
    try {
      const estimate = await getFlowBEstimate(domain)
      const confirmed = window.confirm(
        `Run competitive data check for ${domain}?\n` +
        `Estimated cost: $${estimate.estimated_cost_usd.toFixed(2)} ` +
        `(${estimate.keyword_count} keywords, ${estimate.competitor_count} competitors). ` +
        `This calls the paid DataForSEO API.`
      )
      if (!confirmed) return

      setRunningDomain(domain)
      const snapshot = await runFlowB(domain)
      setSnapshots((prev) => ({ ...prev, [domain]: snapshot }))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRunningDomain(null)
    }
  }

  return (
    <div>
      <h1>Competitive Data</h1>
      {error && <p className="error-banner">{error}</p>}
      {sites.map((site) => {
        const snapshot = snapshots[site.domain]
        return (
          <div key={site.domain} className="competitive-site-block">
            <h2>{site.display_name}</h2>
            <button onClick={() => handleRun(site.domain)} disabled={runningDomain === site.domain}>
              {runningDomain === site.domain ? 'Running…' : 'Run Competitive Data'}
            </button>

            <h3>Rank tracking</h3>
            {snapshot?.rank_tracking ? (
              <table>
                <thead><tr><th>Keyword</th><th>Position</th></tr></thead>
                <tbody>
                  {snapshot.rank_tracking.map((r) => (
                    <tr key={r.keyword}><td>{r.keyword}</td><td>{r.position ?? 'Not found'}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="empty-state">No data yet.</p>}

            <h3>Keyword gap</h3>
            {snapshot?.keyword_gap ? (
              <table>
                <thead><tr><th>Competitor</th><th>Keyword</th><th>Their position</th></tr></thead>
                <tbody>
                  {snapshot.keyword_gap.map((g, i) => (
                    <tr key={i}><td>{g.competitor_domain}</td><td>{g.keyword}</td><td>{g.competitor_position}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="empty-state">No data yet.</p>}

            <h3>Backlinks</h3>
            {snapshot?.backlinks ? (
              <p>
                {snapshot.backlinks.referring_domains ?? '—'} referring domains,{' '}
                {snapshot.backlinks.total_backlinks ?? '—'} total backlinks
              </p>
            ) : <p className="empty-state">No data yet.</p>}
          </div>
        )
      })}
    </div>
  )
}
```

- [ ] **Step 2: Replace `web/frontend/src/App.tsx` with**

```tsx
import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import { getFlowBStatus } from './api'

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <div className="app-layout">
        <nav className="sidebar">
          <h1 className="logo">SEO Audit</h1>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/audit">Site Audit</NavLink>
          <NavLink to="/trends">Trends</NavLink>
          <NavLink to="/schedule">Schedule</NavLink>
          {flowBEnabled && <NavLink to="/competitive">Competitive</NavLink>}
        </nav>
        <main className="content">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
```

Note: the `/competitive` route is always registered, regardless of `flowBEnabled` — reaching
it directly while disabled must show `CompetitivePage`'s own "not configured" message
(it re-checks `getFlowBStatus` itself), not a 404. Only the *nav link* is gated here.

- [ ] **Step 3: Verify it builds**

Run: `cd web/frontend && npm run build`
Expected: build succeeds, no TypeScript errors

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/pages/Competitive.tsx web/frontend/src/App.tsx
git commit -m "Add Competitive page, gate nav link behind Flow B status"
```

---

### Task 8: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Competitive data (Flow B, optional)" section**

Add after the existing "## Scheduling (optional)" section:

```markdown
## Competitive data (Flow B, optional)

Paid competitive data via [DataForSEO](https://dataforseo.com/): rank tracking, keyword
gap analysis, and backlinks. Disabled by default — the app runs identically without it
until you configure an account.

**To enable**, set three environment variables before starting the backend:

```bash
export DATAFORSEO_ENABLED=true
export DATAFORSEO_LOGIN=your-dataforseo-login
export DATAFORSEO_PASSWORD=your-dataforseo-password
```

Then, per site in `config/sites.yaml`, optionally add the keywords to track and
competitors to compare against:

```yaml
sites:
  - domain: example.com
    display_name: Example
    extra_paths: []
    max_pages: 5
    banned_terms: []
    target_keywords: ["widget shop", "buy widgets online"]
    competitors: ["competitor-a.com", "competitor-b.com"]
```

A "Competitive" tab appears in the sidebar once the three environment variables are set.
Each run is manually triggered from that page and shows an estimated cost before you
confirm — this integration never runs automatically (no scheduler support, by design,
since it costs money per call). Cost estimates are approximate; DataForSEO's actual
per-call pricing depends on your account tier.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document Flow B (DataForSEO competitive data) setup"
```

---

### Task 9: Live smoke test (disabled-by-default path)

No credentials exist yet, so this verifies the state that actually ships: Flow B fully
wired but inert. It deliberately makes **no live calls to the real DataForSEO API** — the
enabled-path request/response handling is already covered by Task 1's and Task 5's mocked
tests; this task's job is to prove the disabled path boots cleanly against a real server and
a real database, end to end.

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (all prior sub-project tests + all Flow B tests from Tasks 1-5)

- [ ] **Step 2: Build the frontend**

Run: `cd web/frontend && npm run build`
Expected: build succeeds

- [ ] **Step 3: Start the backend with no DataForSEO env vars set** (the real default —
confirm none are set in the current shell first)

```bash
unset DATAFORSEO_ENABLED DATAFORSEO_LOGIN DATAFORSEO_PASSWORD
source venv/bin/activate
nohup uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 > /tmp/flowb_smoke.log 2>&1 &
sleep 2
```

- [ ] **Step 4: Verify the disabled state end-to-end**

```bash
curl -s http://127.0.0.1:8000/api/flow-b/status
# Expect: {"enabled":false}

curl -s -o /dev/null -w "estimate -> %{http_code}\n" http://127.0.0.1:8000/api/flow-b/estimate/intellifunnellabs.com
# Expect: 403

curl -s -o /dev/null -w "run -> %{http_code}\n" -X POST http://127.0.0.1:8000/api/flow-b/run/intellifunnellabs.com \
  -H "Content-Type: application/json" -d '{"confirm": true}'
# Expect: 403

curl -s -o /dev/null -w "history -> %{http_code}\n" http://127.0.0.1:8000/api/flow-b/history/intellifunnellabs.com
# Expect: 403

curl -s -o /dev/null -w "/competitive -> %{http_code}\n" http://127.0.0.1:8000/competitive
# Expect: 200 (SPA route still serves index.html; the disabled message renders client-side)
```

Confirm no traceback appears in `/tmp/flowb_smoke.log` from any of these requests.

- [ ] **Step 5: Stop the server**

```bash
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

- [ ] **Step 6: If everything passed, there's nothing to commit**

This task is verification-only.
