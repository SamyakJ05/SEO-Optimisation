# seo-audit-tool Web Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Semrush-style local web app (FastAPI backend + React/Vite frontend) on top of the existing `seo-audit-tool` CLI — reads the same `audit_history.db`, adds a 4-page UI, and can trigger new audit runs with a live-streamed log.

**Architecture:** `web/backend/` (FastAPI, read-only SQLite queries + subprocess-based run trigger + SSE streaming) serves a JSON API and, once built, the static `web/frontend/dist/` bundle. `web/frontend/` (React 18 + Vite + TypeScript + react-router-dom + recharts) is a 4-page SPA (Overview, Site Detail, Site Audit, Trends) with a persistent sidebar.

**Tech Stack:** Python 3.11+ (existing venv), FastAPI, uvicorn, Node.js 18+, React 18, Vite 5, TypeScript 5, react-router-dom 6, recharts 2.

## Global Constraints

- Purely additive: no changes to `src/*.py`, `run_audit.py`, `db.py`'s schema, or
  `templates/dashboard.html.j2` — the existing CLI keeps working unchanged.
- No paid dependency, no job queue/Redis — one run at a time, in-memory job tracking.
- Backend runs from the repo root (`/Users/samyak-dev/Development/SEO-Optimisation`);
  `DB_PATH = "audit_history.db"` and `SITES_CONFIG_PATH = "config/sites.yaml"` are relative
  to that, matching `run_audit.py`'s own hardcoded `db_path`.
- `result_json` in `audit_runs` already contains, per site's latest run:
  `{performance, seo, ai_readiness, ui_ux, policy, seo_data, broken_links, ai_result,
  policy_matches, perf_result, gsc_result}` — this is the full parsed shape every backend
  query and every frontend page works from. No schema changes needed.
- All bash/python commands for backend tasks run from the repo root with the existing venv
  activated (`source venv/bin/activate`) — same venv as the original build, just with
  `fastapi`/`uvicorn` added to `requirements.txt` in Task 1.
- All `npm` commands for frontend tasks run from `web/frontend/`.
- Spec: `docs/superpowers/specs/2026-08-09-seo-audit-web-frontend-design.md`.

---

## File Structure

```
web/
  __init__.py
  backend/
    __init__.py
    main.py
    db_queries.py
    sites_config.py
    runs.py
  frontend/
    package.json
    vite.config.ts
    tsconfig.json
    index.html
    src/
      main.tsx
      App.tsx
      index.css
      api.ts
      pages/
        Overview.tsx
        SiteDetail.tsx
        SiteAudit.tsx
        Trends.tsx
      components/
        ScoreBadge.tsx
        TrendChart.tsx
        RunAuditButton.tsx
tests/
  test_db_queries.py
  test_runs.py
  test_main_api.py
```

---

### Task 1: Backend scaffolding

**Files:**
- Create: `web/__init__.py`
- Create: `web/backend/__init__.py`
- Create: `web/backend/sites_config.py`
- Modify: `requirements.txt`

**Interfaces:**
- Produces: `load_sites_config(path: str = "config/sites.yaml") -> list[dict]`, returning
  the same `{domain, display_name, extra_paths, banned_terms}` shape every later task
  consumes as `sites_config`.

- [ ] **Step 1: Create empty package files**

```bash
mkdir -p web/backend
```

`web/__init__.py`:
```python
```

`web/backend/__init__.py`:
```python
```

- [ ] **Step 2: Add FastAPI/uvicorn to `requirements.txt`** (append to the existing file)

```
fastapi==0.115.0
uvicorn[standard]==0.31.0
httpx==0.27.2
```

- [ ] **Step 3: Install the new dependencies into the existing venv**

```bash
source venv/bin/activate
pip install -r requirements.txt
```

- [ ] **Step 4: Write `web/backend/sites_config.py`**

```python
"""Loads config/sites.yaml for domain -> display_name/banned_terms mapping."""
import yaml


def load_sites_config(path: str = "config/sites.yaml") -> list[dict]:
    with open(path) as f:
        config = yaml.safe_load(f)
    return config["sites"]
```

- [ ] **Step 5: Manual verification**

```bash
python3 -c "
from web.backend.sites_config import load_sites_config
sites = load_sites_config('config/sites.yaml')
assert len(sites) == 9
assert sites[0]['domain'] == 'intellifunnellabs.com'
print('sites_config.py OK:', len(sites), 'sites loaded')
"
```

Expected: prints `sites_config.py OK: 9 sites loaded`.

- [ ] **Step 6: Commit**

```bash
git add web/__init__.py web/backend/__init__.py web/backend/sites_config.py requirements.txt
git commit -m "Scaffold web backend package, add FastAPI/uvicorn deps"
```

---

### Task 2: `db_queries.py` — `list_sites_with_latest_scores`

**Files:**
- Create: `web/backend/db_queries.py`
- Test: `tests/test_db_queries.py`

**Interfaces:**
- Consumes: `sites_config` shape from Task 1 (`list[dict]` with `domain`, `display_name`).
- Produces: `list_sites_with_latest_scores(db_path: str, sites_config: list[dict]) ->
  list[dict]`, each item `{domain, display_name, run_timestamp: str|None, scores:
  {performance, seo, ai_readiness, ui_ux, policy} (each float|None), broken_link_count:
  int|None}`. Sites with no runs yet still appear, with all score fields `None`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_db_queries.py
import json
import sqlite3

import pytest

from web.backend.db_queries import list_sites_with_latest_scores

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db_queries.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.db_queries'`

- [ ] **Step 3: Write `web/backend/db_queries.py`**

```python
"""Read-only queries against audit_history.db for the web API."""
import json
import sqlite3


def list_sites_with_latest_scores(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        results = []
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score,
                          broken_link_count, result_json
                   FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT 1""",
                (domain,),
            ).fetchone()
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "run_timestamp": None,
                    "scores": {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None},
                    "broken_link_count": None,
                })
                continue
            parsed = json.loads(row["result_json"])
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "run_timestamp": row["run_timestamp"],
                "scores": {
                    "performance": row["performance_score"],
                    "seo": row["seo_score"],
                    "ai_readiness": row["ai_readiness_score"],
                    "ui_ux": parsed.get("ui_ux"),
                    "policy": parsed.get("policy"),
                },
                "broken_link_count": row["broken_link_count"],
            })
        return results
    finally:
        conn.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db_queries.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Add list_sites_with_latest_scores query with tests"
```

---

### Task 3: `db_queries.py` — `get_site_detail`

**Files:**
- Modify: `web/backend/db_queries.py`
- Modify: `tests/test_db_queries.py`

**Interfaces:**
- Produces: `get_site_detail(db_path: str, domain: str, history_limit: int = 50) -> dict |
  None`. `None` if the domain has no runs. Otherwise `{domain, run_timestamp, report: dict
  (the full parsed result_json), history: list[dict]}` where each history item is
  `{run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count}`,
  ordered oldest → newest.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_db_queries.py
from web.backend.db_queries import get_site_detail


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db_queries.py -k get_site_detail -v`
Expected: FAIL with `ImportError: cannot import name 'get_site_detail'`

- [ ] **Step 3: Append to `web/backend/db_queries.py`**

```python
def get_site_detail(db_path: str, domain: str, history_limit: int = 50) -> dict | None:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        latest = conn.execute(
            """SELECT run_timestamp, result_json FROM audit_runs
               WHERE domain = ? ORDER BY run_timestamp DESC LIMIT 1""",
            (domain,),
        ).fetchone()
        if latest is None:
            return None
        parsed = json.loads(latest["result_json"])
        history_rows = conn.execute(
            """SELECT run_timestamp, performance_score, seo_score, ai_readiness_score, broken_link_count
               FROM audit_runs WHERE domain = ? ORDER BY run_timestamp DESC LIMIT ?""",
            (domain, history_limit),
        ).fetchall()
        history = [dict(r) for r in reversed(history_rows)]
        return {
            "domain": domain,
            "run_timestamp": latest["run_timestamp"],
            "report": parsed,
            "history": history,
        }
    finally:
        conn.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db_queries.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Add get_site_detail query with tests"
```

---

### Task 4: `db_queries.py` — `list_all_issues`

**Files:**
- Modify: `web/backend/db_queries.py`
- Modify: `tests/test_db_queries.py`

**Interfaces:**
- Produces: `list_all_issues(db_path: str, sites_config: list[dict]) -> list[dict]`, each
  item `{domain, type, severity, detail}`. `type` is one of `"broken_link"`,
  `"policy_violation"`, `"js_shell"`. `severity` is `"important"` or `"critical"`.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_db_queries.py
from web.backend.db_queries import list_all_issues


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db_queries.py -k list_all_issues -v`
Expected: FAIL with `ImportError: cannot import name 'list_all_issues'`

- [ ] **Step 3: Append to `web/backend/db_queries.py`**

```python
def list_all_issues(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    issues = []
    try:
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                """SELECT result_json FROM audit_runs
                   WHERE domain = ? ORDER BY run_timestamp DESC LIMIT 1""",
                (domain,),
            ).fetchone()
            if row is None:
                continue
            parsed = json.loads(row["result_json"])
            for link in parsed.get("broken_links", []):
                issues.append({
                    "domain": domain,
                    "type": "broken_link",
                    "severity": "important",
                    "detail": f"{link.get('url')} ({link.get('status') or link.get('error')})",
                })
            for match in parsed.get("policy_matches", []):
                issues.append({
                    "domain": domain,
                    "type": "policy_violation",
                    "severity": "critical",
                    "detail": f'banned term "{match.get("term")}": {match.get("context")}',
                })
            js_shell = parsed.get("ai_result", {}).get("js_shell", {})
            if js_shell.get("is_js_shell"):
                ratio = js_shell.get("ratio", 0)
                issues.append({
                    "domain": domain,
                    "type": "js_shell",
                    "severity": "important",
                    "detail": f"page is a JS shell (raw/rendered ratio {ratio * 100:.1f}%)",
                })
        return issues
    finally:
        conn.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db_queries.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add web/backend/db_queries.py tests/test_db_queries.py
git commit -m "Add list_all_issues query with tests"
```

---

### Task 5: `runs.py` — job tracking core

**Files:**
- Create: `web/backend/runs.py`
- Test: `tests/test_runs.py`

**Interfaces:**
- Produces: `is_busy() -> bool`, `start_run(sites_path: str = "config/sites.yaml", out_dir:
  str = "reports", cwd: str | None = None) -> str` (returns `run_id`, raises `RuntimeError`
  if already busy), `get_job(run_id: str) -> dict | None`, `_pump_output(run_id: str) ->
  None` (internal, reads subprocess stdout into `job["log_lines"]` and marks
  `job["status"] = "done"` with `job["exit_code"]` set on completion).
- Module-level state: `_jobs: dict[str, dict]` — each job is `{process, status
  ("running"|"done"), log_lines: list[str], started_at: float, exit_code: int|None}`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_runs.py
from unittest.mock import MagicMock

import pytest

from web.backend import runs


@pytest.fixture(autouse=True)
def clear_jobs():
    runs._jobs.clear()
    yield
    runs._jobs.clear()


def test_start_run_constructs_correct_command_and_registers_job(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)

    # Mock threading.Thread itself so the background pump never actually runs during
    # this test — with a real thread, an empty stdout iterator plus a non-blocking
    # mocked process.wait() lets _pump_output race to "done" before the assertion
    # below runs. This test is about command construction and job registration, not
    # about the pump's timing (that's covered separately by
    # test_pump_output_appends_lines_and_marks_done, which calls _pump_output
    # synchronously).
    mock_thread = MagicMock()
    mock_thread_class = MagicMock(return_value=mock_thread)
    monkeypatch.setattr(runs.threading, "Thread", mock_thread_class)

    run_id = runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo")

    mock_popen.assert_called_once()
    args, kwargs = mock_popen.call_args
    assert args[0] == ["python", "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports"]
    assert kwargs["cwd"] == "/repo"
    assert run_id in runs._jobs
    assert runs._jobs[run_id]["status"] == "running"
    mock_thread.start.assert_called_once()


def test_start_run_raises_when_busy(monkeypatch):
    runs._jobs["existing"] = {
        "process": MagicMock(), "status": "running", "log_lines": [], "started_at": 0, "exit_code": None,
    }

    with pytest.raises(RuntimeError):
        runs.start_run()


def test_pump_output_appends_lines_and_marks_done():
    mock_process = MagicMock()
    mock_process.stdout = iter(["hello", "world"])
    mock_process.returncode = 0
    runs._jobs["r1"] = {"process": mock_process, "status": "running", "log_lines": [], "started_at": 0, "exit_code": None}

    runs._pump_output("r1")

    job = runs.get_job("r1")
    assert job["log_lines"] == ["hello", "world"]
    assert job["status"] == "done"
    assert job["exit_code"] == 0


def test_get_job_returns_none_for_unknown_id():
    assert runs.get_job("nonexistent") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_runs.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.runs'`

- [ ] **Step 3: Write `web/backend/runs.py`** (this task implements everything except
  `stream_lines_from`, added in Task 6)

```python
"""Audit run job tracking: spawn run_audit.py as a subprocess, track its output."""
import subprocess
import threading
import time
import uuid

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def is_busy() -> bool:
    with _lock:
        return any(job["status"] == "running" for job in _jobs.values())


def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None) -> str:
    if is_busy():
        raise RuntimeError("A run is already in progress")

    run_id = str(uuid.uuid4())
    process = subprocess.Popen(
        ["python", "run_audit.py", "--sites", sites_path, "--out", out_dir],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    with _lock:
        _jobs[run_id] = {
            "process": process,
            "status": "running",
            "log_lines": [],
            "started_at": time.time(),
            "exit_code": None,
        }

    thread = threading.Thread(target=_pump_output, args=(run_id,), daemon=True)
    thread.start()
    return run_id


def _pump_output(run_id: str) -> None:
    job = _jobs[run_id]
    process = job["process"]
    for line in process.stdout:
        with _lock:
            job["log_lines"].append(line.rstrip("\n"))
    process.wait()
    with _lock:
        job["status"] = "done"
        job["exit_code"] = process.returncode


def get_job(run_id: str) -> dict | None:
    with _lock:
        return _jobs.get(run_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_runs.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add web/backend/runs.py tests/test_runs.py
git commit -m "Add runs.py job tracking core with tests"
```

---

### Task 6: `runs.py` — `stream_lines_from`

**Files:**
- Modify: `web/backend/runs.py`
- Modify: `tests/test_runs.py`

**Interfaces:**
- Produces: `stream_lines_from(run_id: str, start_index: int = 0)` — a generator yielding
  `{"event": "log", "data": str}` for each new line, polling every 0.3s while
  `job["status"] == "running"`, then yielding exactly one `{"event": "done", "data":
  str(exit_code)}` and returning. Returns immediately (no yields) if `run_id` is unknown.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_runs.py
def test_stream_lines_from_yields_log_then_done_for_completed_job():
    runs._jobs["r2"] = {
        "process": MagicMock(), "status": "done", "log_lines": ["a", "b"], "started_at": 0, "exit_code": 0,
    }

    events = list(runs.stream_lines_from("r2", start_index=0))

    assert events == [
        {"event": "log", "data": "a"},
        {"event": "log", "data": "b"},
        {"event": "done", "data": "0"},
    ]


def test_stream_lines_from_returns_nothing_for_unknown_run_id():
    events = list(runs.stream_lines_from("nonexistent"))
    assert events == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_runs.py -k stream_lines_from -v`
Expected: FAIL with `AttributeError: module 'web.backend.runs' has no attribute 'stream_lines_from'`

- [ ] **Step 3: Append to `web/backend/runs.py`**

```python
def stream_lines_from(run_id: str, start_index: int = 0):
    """Generator yielding new log lines as they appear, then a final done marker."""
    while True:
        job = get_job(run_id)
        if job is None:
            return
        with _lock:
            new_lines = job["log_lines"][start_index:]
            start_index = len(job["log_lines"])
            status = job["status"]
            exit_code = job["exit_code"]
        for line in new_lines:
            yield {"event": "log", "data": line}
        if status == "done":
            yield {"event": "done", "data": str(exit_code)}
            return
        time.sleep(0.3)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_runs.py -v`
Expected: PASS (all tests in file, 6 total)

- [ ] **Step 5: Commit**

```bash
git add web/backend/runs.py tests/test_runs.py
git commit -m "Add stream_lines_from generator to runs.py"
```

---

### Task 7: `main.py` — FastAPI app

**Files:**
- Create: `web/backend/main.py`
- Test: `tests/test_main_api.py`

**Interfaces:**
- Consumes: `db_queries.list_sites_with_latest_scores`/`get_site_detail`/`list_all_issues`
  (Tasks 2-4), `sites_config.load_sites_config` (Task 1), `runs.start_run`/`get_job`/
  `stream_lines_from` (Tasks 5-6).
- Produces: FastAPI `app` object with routes `GET /api/sites`, `GET /api/sites/{domain}`,
  `GET /api/issues`, `POST /api/runs`, `GET /api/runs/{run_id}/stream`; module-level
  `DB_PATH` and `SITES_CONFIG_PATH` string constants that tests monkeypatch.

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_main_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.main'`

- [ ] **Step 3: Write `web/backend/main.py`**

```python
"""FastAPI app: JSON API + SSE run-trigger + static frontend serving."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from web.backend import db_queries, runs, sites_config

DB_PATH = os.environ.get("AUDIT_DB_PATH", "audit_history.db")
SITES_CONFIG_PATH = os.environ.get("SITES_CONFIG_PATH", "config/sites.yaml")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

app = FastAPI(title="seo-audit-tool")


@app.get("/api/sites")
def api_list_sites():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return db_queries.list_sites_with_latest_scores(DB_PATH, sites)


@app.get("/api/sites/{domain}")
def api_site_detail(domain: str):
    detail = db_queries.get_site_detail(DB_PATH, domain)
    if detail is None:
        raise HTTPException(status_code=404, detail="No audit data for this domain")
    return detail


@app.get("/api/issues")
def api_list_issues():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return db_queries.list_all_issues(DB_PATH, sites)


@app.post("/api/runs")
def api_start_run():
    try:
        run_id = runs.start_run(sites_path=SITES_CONFIG_PATH, out_dir="reports", cwd=REPO_ROOT)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/stream")
def api_stream_run(run_id: str):
    if runs.get_job(run_id) is None:
        raise HTTPException(status_code=404, detail="Unknown run_id")

    def event_generator():
        for event in runs.stream_lines_from(run_id):
            yield f"event: {event['event']}\ndata: {event['data']}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


_frontend_dist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
if os.path.isdir(_frontend_dist):
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_main_api.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add web/backend/main.py tests/test_main_api.py
git commit -m "Add FastAPI main.py with all API routes and tests"
```

---

### Task 8: Frontend scaffolding

**Files:**
- Create: `web/frontend/package.json`
- Create: `web/frontend/vite.config.ts`
- Create: `web/frontend/tsconfig.json`
- Create: `web/frontend/index.html`
- Create: `web/frontend/src/main.tsx`
- Create: `web/frontend/src/App.tsx` (placeholder, replaced in Task 11)
- Create: `web/frontend/src/index.css`

**Interfaces:**
- Produces: a buildable Vite project — `npm run build` in `web/frontend/` must succeed and
  produce `web/frontend/dist/`.

- [ ] **Step 1: Write `web/frontend/package.json`**

```json
{
  "name": "seo-audit-web-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.26.2",
    "recharts": "^2.12.7"
  },
  "devDependencies": {
    "@types/react": "^18.3.5",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.1",
    "typescript": "^5.5.4",
    "vite": "^5.4.2"
  }
}
```

- [ ] **Step 2: Write `web/frontend/vite.config.ts`**

```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    outDir: 'dist',
  },
})
```

- [ ] **Step 3: Write `web/frontend/tsconfig.json`**

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true
  },
  "include": ["src"]
}
```

- [ ] **Step 4: Write `web/frontend/index.html`**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>SEO Audit Dashboard</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 5: Write `web/frontend/src/main.tsx`**

```tsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
```

- [ ] **Step 6: Write placeholder `web/frontend/src/App.tsx`** (replaced with the real
  router + sidebar in Task 11 once the page components exist)

```tsx
export default function App() {
  return <div>SEO Audit Dashboard — scaffolding in progress</div>
}
```

- [ ] **Step 7: Write `web/frontend/src/index.css`**

```css
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #f5f6fa; color: #1a1a2e; }

.app-layout { display: flex; min-height: 100vh; }

.sidebar {
  width: 220px;
  background: #1a1a2e;
  color: #fff;
  padding: 24px 16px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.sidebar .logo { font-size: 18px; margin: 0 0 24px; }
.sidebar a {
  color: #b8b8d1;
  text-decoration: none;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 14px;
}
.sidebar a.active, .sidebar a:hover { background: #33335a; color: #fff; }

.content { flex: 1; padding: 32px; overflow-x: auto; }

.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; }

.scorecard-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.scorecard { background: #fff; border-radius: 10px; padding: 16px; text-decoration: none; color: inherit; box-shadow: 0 1px 3px rgba(0,0,0,0.08); display: block; }
.scorecard h2 { margin: 0 0 2px; font-size: 16px; }
.scorecard .domain { color: #6b7280; font-size: 13px; margin: 0 0 12px; }
.score-rows div { display: flex; justify-content: space-between; padding: 4px 0; font-size: 14px; }

.badge { padding: 2px 10px; border-radius: 6px; font-weight: 600; font-size: 13px; }
.badge-green { background: #d1f4dc; color: #0a6b2d; }
.badge-amber { background: #fff0c2; color: #8a5a00; }
.badge-red { background: #fdd; color: #a3121a; }
.badge-na { background: #e5e5ea; color: #6e6e73; }

.empty-state { color: #9ca3af; font-style: italic; }
.error-banner { background: #fdd; color: #a3121a; padding: 10px 14px; border-radius: 6px; }
.success-banner { background: #d1f4dc; color: #0a6b2d; padding: 10px 14px; border-radius: 6px; }

.run-audit button { background: #2563eb; color: #fff; border: none; padding: 10px 18px; border-radius: 6px; cursor: pointer; font-size: 14px; }
.run-audit button:disabled { opacity: 0.6; cursor: not-allowed; }
.run-log { background: #0f0f1e; color: #d1f4dc; padding: 12px; border-radius: 6px; max-height: 200px; overflow-y: auto; font-size: 12px; margin-top: 8px; }

table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; }
th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid #eee; font-size: 14px; }
tr.severity-critical td:first-child { border-left: 3px solid #a3121a; }
tr.severity-important td:first-child { border-left: 3px solid #8a5a00; }

.filters { display: flex; gap: 12px; margin-bottom: 16px; }
.sort-controls { margin-bottom: 16px; }
.sort-controls button { margin-right: 6px; padding: 4px 10px; border: 1px solid #d1d5db; background: #fff; border-radius: 6px; cursor: pointer; font-size: 13px; }
.sort-controls button.active { background: #2563eb; color: #fff; border-color: #2563eb; }
```

- [ ] **Step 8: Install dependencies and verify the build**

```bash
cd web/frontend
npm install
npm run build
```

Expected: completes with no errors, creates `web/frontend/dist/index.html` and bundled JS.

- [ ] **Step 9: Commit** (do NOT commit `node_modules/` or `dist/` — add a
  `web/frontend/.gitignore` first)

```bash
cat > web/frontend/.gitignore << 'EOF'
node_modules/
dist/
EOF
cd /Users/samyak-dev/Development/SEO-Optimisation
git add web/frontend/.gitignore web/frontend/package.json web/frontend/vite.config.ts web/frontend/tsconfig.json web/frontend/index.html web/frontend/src/main.tsx web/frontend/src/App.tsx web/frontend/src/index.css
git commit -m "Scaffold Vite/React/TypeScript frontend project"
```

(Note: `package-lock.json` will also be present after `npm install` — include it in the
commit too, it's not gitignored and should be, for reproducible installs:
`git add web/frontend/package-lock.json`.)

---

### Task 9: `api.ts` — typed fetch wrappers

**Files:**
- Create: `web/frontend/src/api.ts`

**Interfaces:**
- Produces: TypeScript interfaces `SiteScores`, `SiteSummary`, `SiteDetail`, `Issue`, and
  functions `listSites()`, `getSiteDetail(domain)`, `listIssues()`, `startRun()`,
  `streamRun(runId, onLog, onDone)` — every later frontend task (components, pages)
  imports from this file.

- [ ] **Step 1: Write `web/frontend/src/api.ts`**

```typescript
export interface SiteScores {
  performance: number | null
  seo: number | null
  ai_readiness: number | null
  ui_ux: number | null
  policy: number | null
}

export interface SiteSummary {
  domain: string
  display_name: string
  run_timestamp: string | null
  scores: SiteScores
  broken_link_count: number | null
}

export interface SiteDetail {
  domain: string
  run_timestamp: string
  report: Record<string, any>
  history: Array<{
    run_timestamp: string
    performance_score: number | null
    seo_score: number
    ai_readiness_score: number
    broken_link_count: number
  }>
}

export interface Issue {
  domain: string
  type: string
  severity: string
  detail: string
}

async function getJSON<T>(url: string): Promise<T> {
  const resp = await fetch(url)
  if (!resp.ok) {
    throw new Error(`${url} failed: ${resp.status}`)
  }
  return resp.json()
}

export function listSites(): Promise<SiteSummary[]> {
  return getJSON('/api/sites')
}

export function getSiteDetail(domain: string): Promise<SiteDetail> {
  return getJSON(`/api/sites/${encodeURIComponent(domain)}`)
}

export function listIssues(): Promise<Issue[]> {
  return getJSON('/api/issues')
}

export async function startRun(): Promise<{ run_id: string }> {
  const resp = await fetch('/api/runs', { method: 'POST' })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `start run failed: ${resp.status}`)
  }
  return resp.json()
}

export function streamRun(
  runId: string,
  onLog: (line: string) => void,
  onDone: (exitCode: number) => void,
) {
  const source = new EventSource(`/api/runs/${runId}/stream`)
  source.addEventListener('log', (e) => onLog((e as MessageEvent).data))
  source.addEventListener('done', (e) => {
    onDone(Number((e as MessageEvent).data))
    source.close()
  })
  source.onerror = () => {
    source.close()
  }
  return () => source.close()
}
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd web/frontend
npx tsc --noEmit
```

Expected: no errors (this file isn't imported anywhere yet, `tsc` still type-checks every
file under `src/` per `tsconfig.json`'s `include`).

- [ ] **Step 3: Commit**

```bash
cd /Users/samyak-dev/Development/SEO-Optimisation
git add web/frontend/src/api.ts
git commit -m "Add typed API client for the web frontend"
```

---

### Task 10: Shared components

**Files:**
- Create: `web/frontend/src/components/ScoreBadge.tsx`
- Create: `web/frontend/src/components/TrendChart.tsx`
- Create: `web/frontend/src/components/RunAuditButton.tsx`

**Interfaces:**
- Consumes: `startRun`, `streamRun` from `web/frontend/src/api.ts` (Task 9).
- Produces: `ScoreBadge({value: number | null})`, `TrendChart({history: HistoryPoint[]})`,
  `RunAuditButton()` — all three imported by the page components in Task 11.

- [ ] **Step 1: Write `web/frontend/src/components/ScoreBadge.tsx`**

```tsx
interface Props {
  value: number | null
}

export default function ScoreBadge({ value }: Props) {
  if (value === null || value === undefined) {
    return <span className="badge badge-na">N/A</span>
  }
  const cls = value >= 80 ? 'badge-green' : value >= 50 ? 'badge-amber' : 'badge-red'
  return <span className={`badge ${cls}`}>{value.toFixed(0)}</span>
}
```

- [ ] **Step 2: Write `web/frontend/src/components/TrendChart.tsx`**

```tsx
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'

interface HistoryPoint {
  run_timestamp: string
  performance_score: number | null
  seo_score: number
  ai_readiness_score: number
  broken_link_count: number
}

interface Props {
  history: HistoryPoint[]
}

export default function TrendChart({ history }: Props) {
  if (history.length < 2) {
    return <p className="empty-state">Not enough history yet for a trend chart.</p>
  }
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={history}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="run_timestamp" tick={{ fontSize: 11 }} />
        <YAxis domain={[0, 100]} />
        <Tooltip />
        <Legend />
        <Line type="monotone" dataKey="seo_score" name="SEO" stroke="#2563eb" />
        <Line type="monotone" dataKey="ai_readiness_score" name="AI Readiness" stroke="#16a34a" />
        <Line type="monotone" dataKey="performance_score" name="Performance" stroke="#d97706" connectNulls />
      </LineChart>
    </ResponsiveContainer>
  )
}
```

- [ ] **Step 3: Write `web/frontend/src/components/RunAuditButton.tsx`**

```tsx
import { useState } from 'react'
import { startRun, streamRun } from '../api'

export default function RunAuditButton() {
  const [status, setStatus] = useState<'idle' | 'running' | 'done' | 'error'>('idle')
  const [logLines, setLogLines] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)

  async function handleClick() {
    setError(null)
    setLogLines([])
    setStatus('running')
    try {
      const { run_id } = await startRun()
      streamRun(
        run_id,
        (line) => setLogLines((prev) => [...prev, line]),
        (exitCode) => setStatus(exitCode === 0 ? 'done' : 'error'),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setStatus('error')
    }
  }

  return (
    <div className="run-audit">
      <button onClick={handleClick} disabled={status === 'running'}>
        {status === 'running' ? 'Running…' : 'Run Audit'}
      </button>
      {error && <p className="error-banner">{error}</p>}
      {logLines.length > 0 && <pre className="run-log">{logLines.join('\n')}</pre>}
      {status === 'done' && <p className="success-banner">Run complete.</p>}
      {status === 'error' && !error && <p className="error-banner">Run failed — check the log above.</p>}
    </div>
  )
}
```

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd web/frontend
npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 5: Commit**

```bash
cd /Users/samyak-dev/Development/SEO-Optimisation
git add web/frontend/src/components/
git commit -m "Add ScoreBadge, TrendChart, RunAuditButton components"
```

---

### Task 11: Page components + real `App.tsx`

**Files:**
- Create: `web/frontend/src/pages/Overview.tsx`
- Create: `web/frontend/src/pages/SiteDetail.tsx`
- Create: `web/frontend/src/pages/SiteAudit.tsx`
- Create: `web/frontend/src/pages/Trends.tsx`
- Modify: `web/frontend/src/App.tsx` (replace Task 8's placeholder)

**Interfaces:**
- Consumes: `api.ts` (Task 9), `ScoreBadge`/`TrendChart`/`RunAuditButton` (Task 10).
- Produces: a fully wired 4-route SPA.

- [ ] **Step 1: Write `web/frontend/src/pages/Overview.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listSites, SiteSummary } from '../api'
import ScoreBadge from '../components/ScoreBadge'
import RunAuditButton from '../components/RunAuditButton'

type SortKey = keyof SiteSummary['scores'] | 'domain'

export default function Overview() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('domain')

  useEffect(() => {
    listSites().then(setSites).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">Failed to load sites: {error}</p>
  if (sites === null) return <p>Loading…</p>

  const sorted = [...sites].sort((a, b) => {
    if (sortKey === 'domain') return a.domain.localeCompare(b.domain)
    const av = a.scores[sortKey] ?? -1
    const bv = b.scores[sortKey] ?? -1
    return bv - av
  })

  return (
    <div>
      <div className="page-header">
        <h1>Overview</h1>
        <RunAuditButton />
      </div>
      <div className="sort-controls">
        Sort by:{' '}
        {(['domain', 'performance', 'seo', 'ai_readiness', 'ui_ux', 'policy'] as SortKey[]).map((key) => (
          <button key={key} onClick={() => setSortKey(key)} className={sortKey === key ? 'active' : ''}>
            {key}
          </button>
        ))}
      </div>
      <div className="scorecard-grid">
        {sorted.map((site) => (
          <Link to={`/sites/${encodeURIComponent(site.domain)}`} key={site.domain} className="scorecard">
            <h2>{site.display_name}</h2>
            <p className="domain">{site.domain}</p>
            <div className="score-rows">
              <div><span>Performance</span><ScoreBadge value={site.scores.performance} /></div>
              <div><span>SEO</span><ScoreBadge value={site.scores.seo} /></div>
              <div><span>AI Readiness</span><ScoreBadge value={site.scores.ai_readiness} /></div>
              <div><span>UI/UX</span><ScoreBadge value={site.scores.ui_ux} /></div>
              <div><span>Policy</span><ScoreBadge value={site.scores.policy} /></div>
            </div>
            {site.run_timestamp ? (
              <p className="run-timestamp">Last run: {site.run_timestamp}</p>
            ) : (
              <p className="empty-state">No runs yet</p>
            )}
          </Link>
        ))}
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Write `web/frontend/src/pages/SiteDetail.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getSiteDetail, SiteDetail as SiteDetailType } from '../api'
import ScoreBadge from '../components/ScoreBadge'
import TrendChart from '../components/TrendChart'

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

  if (error) return <p className="error-banner">{error}</p>
  if (detail === null) return <p>Loading…</p>

  const report = detail.report

  return (
    <div>
      <h1>{domain}</h1>
      <p className="run-timestamp">Last run: {detail.run_timestamp}</p>

      <div className="score-rows">
        <div><span>Performance</span><ScoreBadge value={report.performance} /></div>
        <div><span>SEO</span><ScoreBadge value={report.seo} /></div>
        <div><span>AI Readiness</span><ScoreBadge value={report.ai_readiness} /></div>
        <div><span>UI/UX</span><ScoreBadge value={report.ui_ux} /></div>
        <div><span>Policy</span><ScoreBadge value={report.policy} /></div>
      </div>

      <h2>Score Trend</h2>
      <TrendChart history={detail.history} />

      <h2>SEO</h2>
      <p>Title: {report.seo_data?.title || <em>missing</em>}</p>
      <p>Meta description: {report.seo_data?.meta_description || <em>missing</em>}</p>
      <p>Canonical: {report.seo_data?.canonical || <em>missing</em>}</p>
      <p>Word count: {report.seo_data?.word_count}</p>

      <h2>Broken Links ({report.broken_links?.length ?? 0})</h2>
      {report.broken_links?.length ? (
        <ul>
          {report.broken_links.map((link: any) => (
            <li key={link.url}>{link.url} — {link.status ?? link.error}</li>
          ))}
        </ul>
      ) : (
        <p className="empty-state">No broken links found.</p>
      )}

      <h2>AI Crawler Readiness</h2>
      <p>JS shell: {report.ai_result?.js_shell?.is_js_shell ? 'Yes ⚠️' : 'No'}</p>
      <table>
        <thead><tr><th>Crawler</th><th>Status</th></tr></thead>
        <tbody>
          {Object.entries(report.ai_result?.robots ?? {}).map(([agent, status]) => (
            <tr key={agent}><td>{agent}</td><td>{status as string}</td></tr>
          ))}
        </tbody>
      </table>

      <h2>Policy</h2>
      {report.policy_matches?.length ? (
        <ul>
          {report.policy_matches.map((m: any, i: number) => (
            <li key={i}>"{m.term}": {m.context}</li>
          ))}
        </ul>
      ) : (
        <p className="empty-state">No banned terms found.</p>
      )}

      <h2>Core Web Vitals</h2>
      {report.perf_result ? (
        <pre>{JSON.stringify(report.perf_result, null, 2)}</pre>
      ) : (
        <p className="empty-state">Not configured (no PAGESPEED_API_KEY).</p>
      )}

      <h2>Search Console</h2>
      {report.gsc_result ? (
        <div>
          <p>Clicks (90d): {report.gsc_result.clicks}</p>
          <p>Impressions (90d): {report.gsc_result.impressions}</p>
        </div>
      ) : (
        <p className="empty-state">Not configured (no credentials.json).</p>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Write `web/frontend/src/pages/SiteAudit.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listIssues, Issue } from '../api'

export default function SiteAudit() {
  const [issues, setIssues] = useState<Issue[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [filterDomain, setFilterDomain] = useState('')
  const [filterType, setFilterType] = useState('')

  useEffect(() => {
    listIssues().then(setIssues).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">{error}</p>
  if (issues === null) return <p>Loading…</p>

  const filtered = issues.filter(
    (i) => (!filterDomain || i.domain === filterDomain) && (!filterType || i.type === filterType),
  )
  const domains = [...new Set(issues.map((i) => i.domain))]
  const types = [...new Set(issues.map((i) => i.type))]

  return (
    <div>
      <h1>Site Audit</h1>
      <div className="filters">
        <select value={filterDomain} onChange={(e) => setFilterDomain(e.target.value)}>
          <option value="">All domains</option>
          {domains.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        <select value={filterType} onChange={(e) => setFilterType(e.target.value)}>
          <option value="">All types</option>
          {types.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>
      {filtered.length === 0 ? (
        <p className="empty-state">No issues found.</p>
      ) : (
        <table>
          <thead><tr><th>Domain</th><th>Type</th><th>Severity</th><th>Detail</th></tr></thead>
          <tbody>
            {filtered.map((issue, i) => (
              <tr key={i} className={`severity-${issue.severity}`}>
                <td>{issue.domain}</td>
                <td>{issue.type}</td>
                <td>{issue.severity}</td>
                <td>{issue.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
```

- [ ] **Step 4: Write `web/frontend/src/pages/Trends.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listSites, getSiteDetail, SiteSummary, SiteDetail } from '../api'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'

const COLORS = ['#2563eb', '#16a34a', '#d97706', '#dc2626', '#7c3aed', '#0891b2', '#ca8a04', '#db2777', '#059669']

export default function Trends() {
  const [sites, setSites] = useState<SiteSummary[] | null>(null)
  const [details, setDetails] = useState<Record<string, SiteDetail>>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listSites()
      .then(async (list) => {
        setSites(list)
        const entries = await Promise.all(
          list
            .filter((s) => s.run_timestamp)
            .map(async (s) => [s.domain, await getSiteDetail(s.domain)] as const),
        )
        setDetails(Object.fromEntries(entries))
      })
      .catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">{error}</p>
  if (sites === null) return <p>Loading…</p>

  const withHistory = sites.filter((s) => details[s.domain]?.history?.length > 1)

  if (withHistory.length === 0) {
    return <p className="empty-state">Not enough run history yet across any site for trend charts.</p>
  }

  const timestamps = [...new Set(withHistory.flatMap((s) => details[s.domain].history.map((h) => h.run_timestamp)))].sort()
  const merged = timestamps.map((ts) => {
    const row: Record<string, string | number | null> = { run_timestamp: ts }
    withHistory.forEach((s) => {
      const point = details[s.domain].history.find((h) => h.run_timestamp === ts)
      row[s.domain] = point ? point.seo_score : null
    })
    return row
  })

  return (
    <div>
      <h1>Trends</h1>
      <h2>SEO Score Across Sites</h2>
      <ResponsiveContainer width="100%" height={400}>
        <LineChart data={merged}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="run_timestamp" tick={{ fontSize: 11 }} />
          <YAxis domain={[0, 100]} />
          <Tooltip />
          <Legend />
          {withHistory.map((s, i) => (
            <Line key={s.domain} type="monotone" dataKey={s.domain} stroke={COLORS[i % COLORS.length]} connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
```

- [ ] **Step 5: Replace `web/frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app-layout">
        <nav className="sidebar">
          <h1 className="logo">SEO Audit</h1>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/audit">Site Audit</NavLink>
          <NavLink to="/trends">Trends</NavLink>
        </nav>
        <main className="content">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
```

- [ ] **Step 6: Verify the full build**

```bash
cd web/frontend
npm run build
```

Expected: completes with no TypeScript errors, `dist/` regenerated with all 4 pages
bundled.

- [ ] **Step 7: Commit**

```bash
cd /Users/samyak-dev/Development/SEO-Optimisation
git add web/frontend/src/pages/ web/frontend/src/App.tsx
git commit -m "Add Overview, SiteDetail, SiteAudit, Trends pages and wire router"
```

---

### Task 12: README update

**Files:**
- Modify: `README.md`

**Interfaces:**
- None (documentation task).

- [ ] **Step 1: Append a new section to `README.md`**

```markdown

## Web dashboard (optional)

A local Semrush-style web app is available on top of the same `audit_history.db` — a
richer, always-current alternative to the static `reports/dashboard.html`.

### One-time setup

```bash
pip install -r requirements.txt   # fastapi/uvicorn are included
cd web/frontend
npm install
npm run build
cd ../..
```

### Running

```bash
source venv/bin/activate
uvicorn web.backend.main:app --reload
```

Open http://localhost:8000 in your browser. The backend serves the built frontend
directly, so this single command is everything you need day to day. Use the "Run Audit"
button on the Overview page to trigger a new run against all configured sites — its log
streams live in the browser.

### Frontend development mode

If you're editing the frontend itself, run the Vite dev server separately for hot reload
(it proxies `/api` calls to the backend per `web/frontend/vite.config.ts`):

```bash
# terminal 1
source venv/bin/activate && uvicorn web.backend.main:app --reload
# terminal 2
cd web/frontend && npm run dev
```

Then open the Vite dev server's URL (typically http://localhost:5173) instead of 8000.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document the web dashboard in README"
```

---

### Task 13: End-to-end smoke test

**Files:** none created — this task exercises the full stack built in Tasks 1-12.

**Interfaces:** none new.

- [ ] **Step 1: Ensure the frontend is built and start the backend**

```bash
cd web/frontend && npm run build && cd ../..
source venv/bin/activate
uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 &
sleep 2
```

- [ ] **Step 2: Verify the API against the empty-state `audit_history.db`** (this is a
  fresh worktree — no runs have happened here yet, `audit_history.db` doesn't exist on
  disk until Step 4's triggered run creates it via `init_db`. This step proves the
  documented "unaudited sites still appear gracefully" behavior end-to-end, live, for the
  first time — every earlier task only proved it against synthetic fixtures.)

```bash
curl -s http://127.0.0.1:8000/api/sites | python3 -m json.tool
curl -s http://127.0.0.1:8000/api/issues | python3 -m json.tool
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/api/sites/intellifunnellabs.com
```

Expected: `/api/sites` returns all 9 configured domains, every one with `run_timestamp:
null` and all 5 `scores` fields `null` (no crash, no missing entries), `/api/issues`
returns `[]`, and the direct domain lookup returns `404` (no audit data exists for it yet
— confirms `main.py`'s 404 path works against a real, not just fixture, empty DB).

- [ ] **Step 3: Verify the frontend is served correctly**

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/
curl -s http://127.0.0.1:8000/ | grep -o '<title>[^<]*</title>'
```

Expected: `200`, and the title tag shows `SEO Audit Dashboard`.

- [ ] **Step 4: Trigger a real run and confirm the SSE stream completes**

```bash
RUN_ID=$(curl -s -X POST http://127.0.0.1:8000/api/runs | python3 -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
echo "Started run: $RUN_ID"
curl -s -N --max-time 300 http://127.0.0.1:8000/api/runs/$RUN_ID/stream | tee /tmp/run_stream.log
tail -5 /tmp/run_stream.log
```

Expected: a stream of `event: log` / `data: ...` pairs mirroring `run_audit.py`'s own
stdout (per-site "Auditing ..." lines, the final summary table), ending in `event: done` /
`data: 0`. This is a real, full 9-site audit run (crawls all sites, calls PSI/GSC if
configured, otherwise skips gracefully per existing behavior) — it may take several
minutes; the `--max-time 300` gives it room.

- [ ] **Step 5: Confirm a second POST while busy returns 409** (only meaningful if run
  from Step 4 timing allows — otherwise skip this specific check and note it in the report)

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/api/runs
```

Expected: `409` if a run from Step 4 is still in flight, `200` if it already finished —
either is correct, just confirm the code matches actual job state at the time of the call.

- [ ] **Step 6: Re-check `/api/sites` reflects the new run, then stop the server**

```bash
curl -s http://127.0.0.1:8000/api/sites | python3 -m json.tool | grep -A2 '"domain": "intellifunnellabs.com"'
kill %1
```

Expected: `run_timestamp` for intellifunnellabs.com is no longer `null` (it was `null` in
Step 2, before any run existed), and its `scores.seo`/`ai_readiness`/`ui_ux`/`policy` are
now real numbers — confirming the full loop (trigger → subprocess → DB write → API read)
works end-to-end.

- [ ] **Step 7: Fix anything broken, then commit any fixes** (if everything passed, there's
  nothing to commit for this task — it's a verification-only task)

If any step failed, diagnose against the actual error output, fix the specific module
(`web/backend/*.py` or `web/frontend/src/*`), rerun the failing step until green, then:

```bash
git add -A
git commit -m "Fix issues found in end-to-end web app smoke test"
```

---

## Self-Review Notes

- **Spec coverage:** all sections of the design spec map to tasks — backend scaffolding
  (1), `db_queries.py`'s three functions (2-4), `runs.py`'s job tracking + SSE (5-6),
  `main.py`'s full API surface including the static-file mount (7), frontend scaffolding
  (8), `api.ts` (9), shared components (10), all 4 pages + router (11), README (12), and
  the end-to-end smoke test (13) matching the original build's pattern of a final live
  verification task.
- **N/A handling preserved:** `ScoreBadge` renders the same red/amber/green/grey-N/A logic
  as the existing `dashboard.html.j2` template, and `list_sites_with_latest_scores`/
  `get_site_detail` never coerce a missing `performance_score` to `0` — consistent with the
  original build's graceful-degradation contract from its own design spec.
- **Type consistency checked:** the `SiteSummary`/`SiteDetail`/`Issue` TypeScript
  interfaces in `api.ts` (Task 9) match the exact JSON shapes returned by
  `db_queries.py`'s functions (Tasks 2-4) and exposed via `main.py`'s routes (Task 7) —
  `scores.{performance,seo,ai_readiness,ui_ux,policy}` naming is identical on both sides,
  and `report.*` field access in `SiteDetail.tsx` (Task 11) matches the exact keys the
  original build's `run_audit.py` writes into `result_json` (`seo_data`, `broken_links`,
  `ai_result`, `policy_matches`, `perf_result`, `gsc_result`).

## Known scope reductions vs. design spec

This plan intentionally scoped down two items from the original design spec, accepted as
v1 tradeoffs rather than implementer drift: the Trends page renders a single SEO-score
chart instead of one chart per category, and there is no persistent run-status indicator
in the sidebar — `RunAuditButton` (and its live log) lives only on the Overview page,
rather than being visible from anywhere in the app as the spec described. Both were
planning-time decisions to keep the initial build small; revisiting either is a candidate
for a follow-up iteration, not a bug in this implementation.
