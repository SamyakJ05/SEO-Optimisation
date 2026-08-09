# In-app Scheduler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let each site have its own recurring audit schedule (daily/weekly at a chosen
time), executed automatically by a background loop in the already-running FastAPI backend
— no external cron/Task Scheduler setup.

**Architecture:** A new `site_schedules` SQLite table (created via the existing
`init_db`). A pure, clock-injectable `is_schedule_due` function decides due-ness. A
background `asyncio` task (started from `main.py`'s existing `lifespan` hook) ticks every
60s, checks due schedules, and triggers runs through the EXISTING `runs.start_run`
machinery — reusing the same job-tracking/SSE/single-run-at-a-time infrastructure the
manual "Run Audit" button already uses, just scoped to one domain via a new `--domain` CLI
flag on `run_audit.py`.

**Tech Stack:** Same as the existing project — no new Python or npm dependencies (`pydantic`
is already a transitive FastAPI dependency, used directly for request-body validation).

## Global Constraints

- No changes to `templates/dashboard.html.j2` or the existing Overview/SiteDetail/SiteAudit/
  Trends pages — this feature is fully additive (one new page, one new nav link).
- Scheduler fires only while the web server process is running — no catch-up logic for
  missed runs, no timezone handling (server-local time only). Both explicitly out of scope,
  confirmed by the human partner.
- The existing single-run-at-a-time constraint (`runs.py`'s atomic busy-check) is preserved
  and reused as-is — a scheduled run that can't start because another run is in progress
  simply retries on the next 60s tick, no queueing infrastructure added.
- No live network calls, no live subprocess calls, no live Playwright/Chromium launches, no
  real `asyncio.sleep(60)` waits in any test — tests call `scheduler_tick` directly via
  `asyncio.run(...)` with an injected `now`, not the infinite `scheduler_loop` wrapper.
- All commands run from the repo root with the existing venv activated.
- Spec: `docs/superpowers/specs/2026-08-09-in-app-scheduler-design.md`.

---

## File Structure

```
src/
  db.py                    (modified: Task 1)
  scheduler.py               (NEW: Task 3)
run_audit.py                   (modified: Task 4)
web/backend/
  schedule_queries.py           (NEW: Task 2)
  runs.py                        (modified: Task 5)
  scheduler_loop.py               (NEW: Task 6)
  main.py                          (modified: Task 7)
web/frontend/src/
  api.ts                             (modified: Task 8)
  App.tsx                             (modified: Task 8)
  pages/Schedule.tsx                   (NEW: Task 8)
README.md                                 (modified: Task 9)
tests/
  test_db.py                                (modified: Task 1)
  test_schedule_queries.py                    (NEW: Task 2)
  test_scheduler.py                             (NEW: Task 3)
  test_run_audit.py                              (modified: Task 4)
  test_runs.py                                    (modified: Task 5)
  test_scheduler_loop.py                            (NEW: Task 6)
  test_main_api.py                                    (modified: Task 7)
```

---

### Task 1: `src/db.py` — `site_schedules` table

**Files:**
- Modify: `src/db.py`
- Modify: `tests/test_db.py`

**Interfaces:** No function signature changes — `init_db` gains one more `CREATE TABLE IF
NOT EXISTS` statement. `insert_run`/`get_history` untouched.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_db.py
import sqlite3

from src.db import init_db


def test_init_db_creates_site_schedules_table(tmp_path):
    db_path = str(tmp_path / "test3.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "site_schedules" in tables
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db.py -k site_schedules -v`
Expected: FAIL — `"site_schedules" in tables` is `False` against current code.

- [ ] **Step 3: Add the new table to `src/db.py`**

Add a new constant right after the existing `SCHEMA` constant:

```python
SCHEDULES_SCHEMA = """
CREATE TABLE IF NOT EXISTS site_schedules (
    domain TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    frequency TEXT NOT NULL DEFAULT 'daily',
    time_of_day TEXT NOT NULL DEFAULT '02:00',
    day_of_week INTEGER,
    last_scheduled_run_at TEXT
);
"""
```

Change `init_db` to execute both schemas (a single `sqlite3.Cursor.execute()` call can only
run one SQL statement — two separate `.execute()` calls, not one string with both
`CREATE TABLE`s):

```python
def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(SCHEMA)
        conn.execute(SCHEDULES_SCHEMA)
        # Must run before any DML on this connection -- PRAGMA journal_mode
        # can't change mid-transaction, so it stays first if this function grows later.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
    finally:
        conn.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add src/db.py tests/test_db.py
git commit -m "Add site_schedules table to init_db"
```

---

### Task 2: `web/backend/schedule_queries.py`

**Files:**
- Create: `web/backend/schedule_queries.py`
- Create: `tests/test_schedule_queries.py`

**Interfaces:**
- Produces: `list_schedules(db_path: str, sites_config: list[dict]) -> list[dict]` (one
  entry per configured site, defaulting to `enabled: False`/`frequency: "daily"`/
  `time_of_day: "02:00"`/`day_of_week: None`/`last_scheduled_run_at: None` for a site with
  no row yet — same "unaudited sites still appear gracefully" pattern as
  `db_queries.list_sites_with_latest_scores`), `upsert_schedule(db_path: str, domain: str,
  enabled: bool, frequency: str, time_of_day: str, day_of_week: int | None) -> None`,
  `get_all_enabled_schedules(db_path: str) -> list[dict]` (raw rows, `enabled=1` only, for
  the scheduler loop — Task 6), `update_last_scheduled_run(db_path: str, domain: str,
  timestamp: str) -> None`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_schedule_queries.py
import pytest

from src.db import init_db
from web.backend.schedule_queries import (
    get_all_enabled_schedules,
    list_schedules,
    update_last_scheduled_run,
    upsert_schedule,
)


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


def test_list_schedules_defaults_for_site_with_no_row(db_path):
    sites_config = [{"domain": "example.com", "display_name": "Example"}]

    schedules = list_schedules(db_path, sites_config)

    assert len(schedules) == 1
    assert schedules[0]["domain"] == "example.com"
    assert schedules[0]["enabled"] is False
    assert schedules[0]["frequency"] == "daily"
    assert schedules[0]["time_of_day"] == "02:00"
    assert schedules[0]["last_scheduled_run_at"] is None


def test_upsert_schedule_then_list_reflects_it(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="weekly", time_of_day="09:30", day_of_week=2)

    schedules = list_schedules(db_path, [{"domain": "example.com", "display_name": "Example"}])

    assert schedules[0]["enabled"] is True
    assert schedules[0]["frequency"] == "weekly"
    assert schedules[0]["time_of_day"] == "09:30"
    assert schedules[0]["day_of_week"] == 2


def test_upsert_schedule_twice_updates_existing_row(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)
    upsert_schedule(db_path, "example.com", enabled=False, frequency="daily", time_of_day="02:00", day_of_week=None)

    schedules = list_schedules(db_path, [{"domain": "example.com", "display_name": "Example"}])

    assert len(schedules) == 1
    assert schedules[0]["enabled"] is False


def test_get_all_enabled_schedules_excludes_disabled(db_path):
    upsert_schedule(db_path, "enabled-site.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)
    upsert_schedule(db_path, "disabled-site.com", enabled=False, frequency="daily", time_of_day="02:00", day_of_week=None)

    enabled = get_all_enabled_schedules(db_path)

    domains = [s["domain"] for s in enabled]
    assert "enabled-site.com" in domains
    assert "disabled-site.com" not in domains


def test_update_last_scheduled_run_persists(db_path):
    upsert_schedule(db_path, "example.com", enabled=True, frequency="daily", time_of_day="02:00", day_of_week=None)

    update_last_scheduled_run(db_path, "example.com", "2026-08-09T14:00:00")

    enabled = get_all_enabled_schedules(db_path)
    assert enabled[0]["last_scheduled_run_at"] == "2026-08-09T14:00:00"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_schedule_queries.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.schedule_queries'`

- [ ] **Step 3: Write `web/backend/schedule_queries.py`**

```python
"""Read/write queries for per-site audit schedules, stored in audit_history.db."""
import sqlite3


def list_schedules(db_path: str, sites_config: list[dict]) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        results = []
        for site in sites_config:
            domain = site["domain"]
            row = conn.execute(
                "SELECT enabled, frequency, time_of_day, day_of_week, last_scheduled_run_at "
                "FROM site_schedules WHERE domain = ?",
                (domain,),
            ).fetchone()
            if row is None:
                results.append({
                    "domain": domain,
                    "display_name": site.get("display_name", domain),
                    "enabled": False,
                    "frequency": "daily",
                    "time_of_day": "02:00",
                    "day_of_week": None,
                    "last_scheduled_run_at": None,
                })
                continue
            results.append({
                "domain": domain,
                "display_name": site.get("display_name", domain),
                "enabled": bool(row["enabled"]),
                "frequency": row["frequency"],
                "time_of_day": row["time_of_day"],
                "day_of_week": row["day_of_week"],
                "last_scheduled_run_at": row["last_scheduled_run_at"],
            })
        return results
    finally:
        conn.close()


def upsert_schedule(
    db_path: str,
    domain: str,
    enabled: bool,
    frequency: str,
    time_of_day: str,
    day_of_week: int | None,
) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            """INSERT INTO site_schedules (domain, enabled, frequency, time_of_day, day_of_week)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(domain) DO UPDATE SET
                 enabled = excluded.enabled,
                 frequency = excluded.frequency,
                 time_of_day = excluded.time_of_day,
                 day_of_week = excluded.day_of_week""",
            (domain, int(enabled), frequency, time_of_day, day_of_week),
        )
        conn.commit()
    finally:
        conn.close()


def get_all_enabled_schedules(db_path: str) -> list[dict]:
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT domain, enabled, frequency, time_of_day, day_of_week, last_scheduled_run_at "
            "FROM site_schedules WHERE enabled = 1"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def update_last_scheduled_run(db_path: str, domain: str, timestamp: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(
            "UPDATE site_schedules SET last_scheduled_run_at = ? WHERE domain = ?",
            (timestamp, domain),
        )
        conn.commit()
    finally:
        conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_schedule_queries.py -v`
Expected: PASS (all 5 tests)

- [ ] **Step 5: Commit**

```bash
git add web/backend/schedule_queries.py tests/test_schedule_queries.py
git commit -m "Add schedule_queries.py CRUD for per-site audit schedules"
```

---

### Task 3: `src/scheduler.py` — `is_schedule_due`

**Files:**
- Create: `src/scheduler.py`
- Create: `tests/test_scheduler.py`

**Interfaces:**
- Produces: `is_schedule_due(schedule: dict, now: datetime.datetime) -> bool`. `schedule`
  has keys `enabled` (bool or truthy int), `frequency` ("daily"|"weekly"), `time_of_day`
  ("HH:MM"), `day_of_week` (int 0-6 or None), `last_scheduled_run_at` (ISO string,
  `datetime`, or `None`). Pure function, no I/O, no real clock — `now` is always injected.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_scheduler.py
import datetime

from src.scheduler import is_schedule_due


def test_daily_not_due_before_scheduled_time():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 13, 59)
    assert is_schedule_due(schedule, now) is False


def test_daily_due_at_scheduled_time():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 14, 0)
    assert is_schedule_due(schedule, now) is True


def test_daily_due_after_scheduled_time_same_day_if_never_run():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 18, 0)
    assert is_schedule_due(schedule, now) is True


def test_daily_not_due_again_same_day_after_already_run():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": "2026-08-09T14:05:00"}
    now = datetime.datetime(2026, 8, 9, 18, 0)
    assert is_schedule_due(schedule, now) is False


def test_daily_due_again_next_day():
    schedule = {"enabled": True, "frequency": "daily", "time_of_day": "14:00", "day_of_week": None, "last_scheduled_run_at": "2026-08-09T14:05:00"}
    now = datetime.datetime(2026, 8, 10, 14, 1)
    assert is_schedule_due(schedule, now) is True


def test_disabled_schedule_never_due():
    schedule = {"enabled": False, "frequency": "daily", "time_of_day": "00:00", "day_of_week": None, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 23, 59)
    assert is_schedule_due(schedule, now) is False


def test_weekly_not_due_on_wrong_day():
    # day_of_week=0 is Monday; 2026-08-09 is a Sunday (weekday()==6)
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 9, 10, 0)
    assert is_schedule_due(schedule, now) is False


def test_weekly_due_on_correct_day_and_time():
    # 2026-08-10 is a Monday (weekday()==0)
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": None}
    now = datetime.datetime(2026, 8, 10, 9, 30)
    assert is_schedule_due(schedule, now) is True


def test_weekly_not_due_again_within_same_week():
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": "2026-08-10T09:05:00"}
    now = datetime.datetime(2026, 8, 10, 12, 0)
    assert is_schedule_due(schedule, now) is False


def test_weekly_due_again_after_7_days():
    schedule = {"enabled": True, "frequency": "weekly", "time_of_day": "09:00", "day_of_week": 0, "last_scheduled_run_at": "2026-08-10T09:05:00"}
    now = datetime.datetime(2026, 8, 17, 9, 30)  # next Monday
    assert is_schedule_due(schedule, now) is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_scheduler.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.scheduler'`

- [ ] **Step 3: Write `src/scheduler.py`**

```python
"""Pure scheduling logic: decide whether a per-site schedule is due to run right now."""
import datetime


def is_schedule_due(schedule: dict, now: datetime.datetime) -> bool:
    if not schedule["enabled"]:
        return False

    hour, minute = map(int, schedule["time_of_day"].split(":"))
    scheduled_today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    last_run = schedule.get("last_scheduled_run_at")
    if isinstance(last_run, str):
        last_run = datetime.datetime.fromisoformat(last_run)

    if schedule["frequency"] == "daily":
        if now < scheduled_today:
            return False
        if last_run is not None and last_run.date() == now.date():
            return False
        return True

    if schedule["frequency"] == "weekly":
        if now.weekday() != schedule["day_of_week"]:
            return False
        if now < scheduled_today:
            return False
        if last_run is not None and (now.date() - last_run.date()).days < 7:
            return False
        return True

    return False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_scheduler.py -v`
Expected: PASS (all 10 tests)

- [ ] **Step 5: Commit**

```bash
git add src/scheduler.py tests/test_scheduler.py
git commit -m "Add pure is_schedule_due scheduling logic with tests"
```

---

### Task 4: `run_audit.py` — `--domain` flag

**Files:**
- Modify: `run_audit.py`
- Modify: `tests/test_run_audit.py`

**Interfaces:**
- Produces: `filter_sites_by_domain(sites: list[dict], domain: str | None) -> list[dict] |
  None` (pure helper — returns `sites` unchanged if `domain` is falsy, the filtered
  single-site list if it matches, `None` if `domain` was given but nothing matched).
  `main()` gains a `--domain` CLI arg, using this helper right after loading the YAML
  config; exits non-zero with a logged error if the helper returns `None`.

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_run_audit.py
from run_audit import filter_sites_by_domain


def test_filter_sites_by_domain_no_filter_returns_all():
    sites = [{"domain": "a.com"}, {"domain": "b.com"}]
    assert filter_sites_by_domain(sites, None) == sites


def test_filter_sites_by_domain_matches_one():
    sites = [{"domain": "a.com"}, {"domain": "b.com"}]
    assert filter_sites_by_domain(sites, "b.com") == [{"domain": "b.com"}]


def test_filter_sites_by_domain_no_match_returns_none():
    sites = [{"domain": "a.com"}]
    assert filter_sites_by_domain(sites, "nonexistent.com") is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run_audit.py -k filter_sites_by_domain -v`
Expected: FAIL with `ImportError: cannot import name 'filter_sites_by_domain'`

- [ ] **Step 3: Add `filter_sites_by_domain` and wire `--domain` into `run_audit.py`**

Add `import sys` to the existing import block at the top of `run_audit.py` (alongside
`argparse`, `datetime`, `json`, `logging`, `os`).

Add this function (place it right after `build_result_json`, before `main`):

```python
def filter_sites_by_domain(sites: list[dict], domain: str | None) -> list[dict] | None:
    """Returns the filtered site list, or None if --domain was given but didn't match anything."""
    if not domain:
        return sites
    matching = [s for s in sites if s["domain"] == domain]
    return matching if matching else None
```

In `main()`, add the argument:
```python
    parser.add_argument("--domain", default=None, help="Audit only this one domain from the config, instead of every configured site")
```
(add this line right after the existing `parser.add_argument("--out", ...)` line, before
`args = parser.parse_args()`).

Right after `config = yaml.safe_load(f)` (still inside the `with open(args.sites) as f:`
block's aftermath, before `os.makedirs(args.out, exist_ok=True)`), add:
```python
    filtered_sites = filter_sites_by_domain(config["sites"], args.domain)
    if filtered_sites is None:
        logger.error("--domain %s not found in %s", args.domain, args.sites)
        sys.exit(1)
    config["sites"] = filtered_sites
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_audit.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add run_audit.py tests/test_run_audit.py
git commit -m "Add --domain flag to run_audit.py for single-site runs"
```

---

### Task 5: `web/backend/runs.py` — `domain` parameter

**Files:**
- Modify: `web/backend/runs.py`
- Modify: `tests/test_runs.py`

**Interfaces:**
- `start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str |
  None = None, domain: str | None = None) -> str` — new optional `domain` parameter,
  appended as `--domain <domain>` to the subprocess argv only when provided (omitting it
  keeps today's "run every configured site" behavior identical).

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_runs.py
def test_start_run_includes_domain_flag_when_provided(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)
    mock_thread = MagicMock()
    monkeypatch.setattr(runs.threading, "Thread", MagicMock(return_value=mock_thread))

    runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo", domain="example.com")

    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports", "--domain", "example.com"]


def test_start_run_omits_domain_flag_when_not_provided(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)
    mock_thread = MagicMock()
    monkeypatch.setattr(runs.threading, "Thread", MagicMock(return_value=mock_thread))

    runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo")

    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports"]
```

(`sys` is already imported in `tests/test_runs.py` from the earlier bug-fix pass — no new
import needed.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runs.py -k domain_flag -v`
Expected: FAIL with `TypeError: start_run() got an unexpected keyword argument 'domain'`

- [ ] **Step 3: Update `start_run` in `web/backend/runs.py`**

Replace the function signature and command-construction lines:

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

    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except Exception:
        with _lock:
            del _jobs[run_id]
        raise

    with _lock:
        _jobs[run_id]["process"] = process

    thread = threading.Thread(target=_pump_output, args=(run_id,), daemon=True)
    thread.start()
    return run_id
```

(Everything else in the file — `is_busy`, `_pump_output`, `get_job`, `stream_lines_from` —
is unchanged.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runs.py -v`
Expected: PASS (all tests in file)

- [ ] **Step 5: Commit**

```bash
git add web/backend/runs.py tests/test_runs.py
git commit -m "Add optional domain parameter to start_run for single-site scheduled runs"
```

---

### Task 6: `web/backend/scheduler_loop.py`

**Files:**
- Create: `web/backend/scheduler_loop.py`
- Create: `tests/test_scheduler_loop.py`

**Interfaces:**
- Consumes: `schedule_queries.get_all_enabled_schedules`/`update_last_scheduled_run` (Task
  2), `src.scheduler.is_schedule_due` (Task 3), `runs.start_run` (Task 5, with `domain`).
- Produces: `async def scheduler_tick(db_path: str, sites_path: str, repo_root: str, now:
  datetime.datetime | None = None) -> list[str]` (runs one check-and-trigger pass, returns
  the domains it started a run for — directly testable via `asyncio.run(...)`, no real
  sleep). `async def scheduler_loop(db_path: str, sites_path: str, repo_root: str,
  interval_seconds: int = 60) -> None` (infinite wrapper: tick, then sleep, forever —
  consumed by Task 7's `lifespan`, not unit-tested directly, since testing an infinite loop
  with a fixed sleep interval has no clean bounded-time test strategy; its body is a thin,
  low-risk wrapper around the thoroughly-tested `scheduler_tick`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_scheduler_loop.py
import asyncio
import datetime
from unittest.mock import patch

import pytest

from src.db import init_db
from web.backend import schedule_queries
from web.backend.scheduler_loop import scheduler_tick


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


def test_scheduler_tick_triggers_due_site_and_updates_last_run(db_path):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    schedule_queries.upsert_schedule(db_path, "not-due.com", enabled=True, frequency="daily", time_of_day="23:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", return_value="fake-run-id") as mock_start:
        triggered = asyncio.run(scheduler_tick(db_path, "config/sites.yaml", "/repo", now=now))

    assert triggered == ["due.com"]
    mock_start.assert_called_once_with(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo", domain="due.com")

    updated = schedule_queries.get_all_enabled_schedules(db_path)
    due_row = next(s for s in updated if s["domain"] == "due.com")
    assert due_row["last_scheduled_run_at"] == "2026-08-09T10:00:00"


def test_scheduler_tick_skips_when_run_already_in_progress(db_path):
    schedule_queries.upsert_schedule(db_path, "due.com", enabled=True, frequency="daily", time_of_day="09:00", day_of_week=None)
    now = datetime.datetime(2026, 8, 9, 10, 0)

    with patch("web.backend.scheduler_loop.runs.start_run", side_effect=RuntimeError("busy")):
        triggered = asyncio.run(scheduler_tick(db_path, "config/sites.yaml", "/repo", now=now))

    assert triggered == []
    updated = schedule_queries.get_all_enabled_schedules(db_path)
    assert updated[0]["last_scheduled_run_at"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_scheduler_loop.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'web.backend.scheduler_loop'`

- [ ] **Step 3: Write `web/backend/scheduler_loop.py`**

```python
"""Background loop: periodically checks per-site schedules and triggers due runs."""
import asyncio
import datetime
import logging

from src.scheduler import is_schedule_due
from web.backend import runs, schedule_queries

logger = logging.getLogger(__name__)


async def scheduler_tick(db_path: str, sites_path: str, repo_root: str, now: datetime.datetime | None = None) -> list[str]:
    """Runs one check-and-trigger pass. Returns the list of domains it started a run for."""
    if now is None:
        now = datetime.datetime.now()

    triggered = []
    for schedule in schedule_queries.get_all_enabled_schedules(db_path):
        if not is_schedule_due(schedule, now):
            continue
        try:
            runs.start_run(sites_path=sites_path, out_dir="reports", cwd=repo_root, domain=schedule["domain"])
        except RuntimeError:
            logger.info("Skipping scheduled run for %s -- another run is already in progress", schedule["domain"])
            continue
        schedule_queries.update_last_scheduled_run(db_path, schedule["domain"], now.isoformat(timespec="seconds"))
        triggered.append(schedule["domain"])
    return triggered


async def scheduler_loop(db_path: str, sites_path: str, repo_root: str, interval_seconds: int = 60) -> None:
    while True:
        try:
            await scheduler_tick(db_path, sites_path, repo_root)
        except Exception:
            logger.exception("Scheduler tick failed")
        await asyncio.sleep(interval_seconds)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_scheduler_loop.py -v`
Expected: PASS (both tests)

- [ ] **Step 5: Commit**

```bash
git add web/backend/scheduler_loop.py tests/test_scheduler_loop.py
git commit -m "Add scheduler_loop.py background tick/trigger logic with tests"
```

---

### Task 7: `web/backend/main.py` — lifespan wiring + schedule API

**Files:**
- Modify: `web/backend/main.py`
- Modify: `tests/test_main_api.py`

**Interfaces:**
- Consumes: `scheduler_loop.scheduler_loop` (Task 6), `schedule_queries.list_schedules`/
  `upsert_schedule` (Task 2).
- Produces: `GET /api/schedules`, `PUT /api/schedules/{domain}` routes. `lifespan` now also
  starts and cleanly cancels the background scheduler task.

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_main_api.py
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
```

(These reuse the existing `temp_env` fixture already defined in `tests/test_main_api.py`,
same as every other test in that file.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_main_api.py -k schedule -v`
Expected: FAIL with 404s (routes don't exist yet).

- [ ] **Step 3: Update `web/backend/main.py`**

Add to the imports at the top:
```python
import asyncio
import contextlib
import re
```
(alongside the existing `import os`), and:
```python
from pydantic import BaseModel
```
(alongside the existing `fastapi` imports), and change:
```python
from web.backend import db_queries, runs, sites_config
```
to:
```python
from web.backend import db_queries, runs, schedule_queries, sites_config
from web.backend.scheduler_loop import scheduler_loop
```

Replace the `lifespan` function:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # The web API can be started before any audit run has ever created
    # audit_history.db (run_audit.py normally calls init_db as its first
    # step). Read-only endpoints must still degrade gracefully to an
    # empty-state response instead of crashing with "no such table", so
    # make sure the schema exists as soon as the app boots.
    init_db(DB_PATH)
    scheduler_task = asyncio.create_task(scheduler_loop(DB_PATH, SITES_CONFIG_PATH, REPO_ROOT))
    yield
    scheduler_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await scheduler_task
```

Add a new Pydantic model and the two new routes. Place them after the existing
`/api/runs/{run_id}/stream` route and before the `_frontend_dist`/static-mount/catch-all
block at the bottom of the file:

```python
class ScheduleUpdate(BaseModel):
    enabled: bool
    frequency: str
    time_of_day: str
    day_of_week: int | None = None


@app.get("/api/schedules")
def api_list_schedules():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return schedule_queries.list_schedules(DB_PATH, sites)


@app.put("/api/schedules/{domain}")
def api_update_schedule(domain: str, body: ScheduleUpdate):
    if body.frequency not in ("daily", "weekly"):
        raise HTTPException(status_code=400, detail="frequency must be 'daily' or 'weekly'")
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", body.time_of_day):
        raise HTTPException(status_code=400, detail="time_of_day must be HH:MM (24h)")
    if body.frequency == "weekly" and (body.day_of_week is None or not (0 <= body.day_of_week <= 6)):
        raise HTTPException(status_code=400, detail="day_of_week (0-6) is required when frequency is 'weekly'")
    schedule_queries.upsert_schedule(DB_PATH, domain, body.enabled, body.frequency, body.time_of_day, body.day_of_week)
    return {"status": "ok"}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_main_api.py -v`
Expected: PASS (all tests in file, including the pre-existing `test_lifespan_initializes_db_schema_on_fresh_database`
— that test uses `with TestClient(app) as fresh_client:`, which now ALSO starts and
cleanly cancels the scheduler background task on exit; confirm it still passes quickly,
not hanging for the full 60s tick interval — `asyncio.create_task` + `task.cancel()` inside
an `asynccontextmanager` should cancel promptly regardless of the sleep duration, but this
is worth watching directly rather than assuming).

- [ ] **Step 5: Commit**

```bash
git add web/backend/main.py tests/test_main_api.py
git commit -m "Wire scheduler background task into lifespan, add schedule API routes"
```

---

### Task 8: Frontend — `api.ts`, `Schedule.tsx`, `App.tsx`

**Files:**
- Modify: `web/frontend/src/api.ts`
- Create: `web/frontend/src/pages/Schedule.tsx`
- Modify: `web/frontend/src/App.tsx`

**Interfaces:**
- Produces: `Schedule` TypeScript interface, `listSchedules()`, `updateSchedule(domain,
  update)` in `api.ts`. `SchedulePage` default export in `pages/Schedule.tsx`. `App.tsx`
  gains a `/schedule` route and a 4th sidebar `NavLink`.

- [ ] **Step 1: Append to `web/frontend/src/api.ts`**

```typescript
export interface Schedule {
  domain: string
  display_name: string
  enabled: boolean
  frequency: 'daily' | 'weekly'
  time_of_day: string
  day_of_week: number | null
  last_scheduled_run_at: string | null
}

export function listSchedules(): Promise<Schedule[]> {
  return getJSON('/api/schedules')
}

export async function updateSchedule(domain: string, update: {
  enabled: boolean
  frequency: 'daily' | 'weekly'
  time_of_day: string
  day_of_week: number | null
}): Promise<void> {
  const resp = await fetch(`/api/schedules/${encodeURIComponent(domain)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(update),
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.detail || `update schedule failed: ${resp.status}`)
  }
}
```

- [ ] **Step 2: Write `web/frontend/src/pages/Schedule.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { listSchedules, updateSchedule, Schedule } from '../api'

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export default function SchedulePage() {
  const [schedules, setSchedules] = useState<Schedule[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [savingDomain, setSavingDomain] = useState<string | null>(null)

  useEffect(() => {
    listSchedules().then(setSchedules).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error-banner">{error}</p>
  if (schedules === null) return <p>Loading…</p>

  async function handleChange(domain: string, patch: Partial<Schedule>) {
    const current = schedules!.find((s) => s.domain === domain)!
    const updated = { ...current, ...patch }
    setSchedules(schedules!.map((s) => (s.domain === domain ? updated : s)))
    setSavingDomain(domain)
    try {
      await updateSchedule(domain, {
        enabled: updated.enabled,
        frequency: updated.frequency,
        time_of_day: updated.time_of_day,
        day_of_week: updated.frequency === 'weekly' ? (updated.day_of_week ?? 0) : null,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSavingDomain(null)
    }
  }

  return (
    <div>
      <h1>Schedule</h1>
      <p className="empty-state">
        Runs only while this server is running — no external cron needed, but a closed app
        or sleeping machine means a scheduled run is simply skipped, not caught up.
      </p>
      <table>
        <thead>
          <tr>
            <th>Site</th>
            <th>Enabled</th>
            <th>Frequency</th>
            <th>Time</th>
            <th>Day</th>
            <th>Last scheduled run</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {schedules.map((s) => (
            <tr key={s.domain}>
              <td>{s.display_name}</td>
              <td>
                <input
                  type="checkbox"
                  checked={s.enabled}
                  onChange={(e) => handleChange(s.domain, { enabled: e.target.checked })}
                />
              </td>
              <td>
                <select
                  value={s.frequency}
                  onChange={(e) => handleChange(s.domain, { frequency: e.target.value as 'daily' | 'weekly' })}
                >
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                </select>
              </td>
              <td>
                <input
                  type="time"
                  value={s.time_of_day}
                  onChange={(e) => handleChange(s.domain, { time_of_day: e.target.value })}
                />
              </td>
              <td>
                {s.frequency === 'weekly' ? (
                  <select
                    value={s.day_of_week ?? 0}
                    onChange={(e) => handleChange(s.domain, { day_of_week: Number(e.target.value) })}
                  >
                    {DAY_NAMES.map((name, i) => (
                      <option key={i} value={i}>{name}</option>
                    ))}
                  </select>
                ) : (
                  <span className="empty-state">—</span>
                )}
              </td>
              <td>{s.last_scheduled_run_at ?? <span className="empty-state">Never</span>}</td>
              <td>{savingDomain === s.domain ? 'Saving…' : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
```

- [ ] **Step 3: Replace `web/frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'

export default function App() {
  return (
    <BrowserRouter>
      <div className="app-layout">
        <nav className="sidebar">
          <h1 className="logo">SEO Audit</h1>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/audit">Site Audit</NavLink>
          <NavLink to="/trends">Trends</NavLink>
          <NavLink to="/schedule">Schedule</NavLink>
        </nav>
        <main className="content">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
```

- [ ] **Step 4: Verify the build**

```bash
cd web/frontend
npx tsc --noEmit
npm run build
cd ../..
```

Expected: no TypeScript errors, build succeeds, `dist/` regenerated.

- [ ] **Step 5: Commit**

```bash
git add web/frontend/src/api.ts web/frontend/src/pages/Schedule.tsx web/frontend/src/App.tsx
git commit -m "Add Schedule page, API client functions, and sidebar nav link"
```

---

### Task 9: README update

**Files:**
- Modify: `README.md`

**Interfaces:** None (documentation task).

- [ ] **Step 1: Add a "## Scheduling (optional)" section to `README.md`**, inserted after
  the existing "### Frontend development mode" section (at the end of the file):

```markdown

## Scheduling (optional)

Each site can have its own recurring audit schedule, configured from the web dashboard's
Schedule page (`/schedule`) — no external cron/Task Scheduler setup needed.

- **Daily** or **weekly** (at a chosen day and time), server-local time — no timezone
  conversion, no cron-expression syntax.
- Runs automatically while `uvicorn` is running, via a background check every 60 seconds.
  **If the server isn't running at the scheduled time (closed, machine asleep), that run is
  simply skipped** — there's no catch-up mechanism. Leave the server running (e.g. on an
  always-on machine) if you want schedules to actually fire reliably.
- Scheduled runs share the same single-run-at-a-time behavior as the manual "Run Audit"
  button — if another run is already in progress when a site becomes due, it's retried on
  the next check, not queued or dropped.
- Prefer real OS-level scheduling (cron, launchd, Task Scheduler) if you need runs to fire
  even when the web app isn't open — this feature is a convenience for when you're already
  running the dashboard, not a replacement for a dedicated scheduler.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document the in-app scheduler in README"
```

---

### Task 10: Live smoke test

**Files:** none created — this task exercises the full stack built in Tasks 1-9.

**Interfaces:** none new.

- [ ] **Step 1: Run the full test suite**

```bash
source venv/bin/activate
pytest -v
```

Expected: all tests pass — the prior suite plus every new test from Tasks 1-7 — 0 failures.

- [ ] **Step 2: Build the frontend and start the backend**

```bash
cd web/frontend && npm run build && cd ../..
uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 &
sleep 2
```

- [ ] **Step 3: Verify the server started cleanly with the scheduler task running**

```bash
curl -s -o /dev/null -w "/ -> %{http_code}\n" http://127.0.0.1:8000/
curl -s http://127.0.0.1:8000/api/schedules | python3 -m json.tool
curl -s -o /dev/null -w "/schedule -> %{http_code}\n" http://127.0.0.1:8000/schedule
```

Expected: `/` returns 200, `/api/schedules` returns one entry per configured site (all
`enabled: false` if this is a fresh DB), `/schedule` returns 200 (the SPA catch-all serving
`index.html` for the new client route).

- [ ] **Step 4: Set a schedule via the API and confirm it persists**

```bash
DOMAIN=$(curl -s http://127.0.0.1:8000/api/sites | python3 -c "import sys,json; print(json.load(sys.stdin)[0]['domain'])")
echo "Using domain: $DOMAIN"
curl -s -X PUT "http://127.0.0.1:8000/api/schedules/$DOMAIN" \
  -H "Content-Type: application/json" \
  -d '{"enabled": true, "frequency": "daily", "time_of_day": "23:59", "day_of_week": null}'
curl -s http://127.0.0.1:8000/api/schedules | python3 -m json.tool | grep -A6 "\"domain\": \"$DOMAIN\""
```

Expected: the PUT returns `{"status": "ok"}`, and the subsequent GET shows that domain's
`enabled: true`, `frequency: "daily"`, `time_of_day: "23:59"` — confirming the schedule
round-trips through the real database, not just in tests.

- [ ] **Step 5: Confirm the scheduler tick doesn't crash the server over a short observation window**

Since a real daily/weekly schedule won't naturally fire during a short smoke test, this
step just confirms the background loop is alive and not raising — check the server's
stdout/stderr for any traceback during a brief wait:

```bash
sleep 5
jobs -l
```

Expected: the background `uvicorn` job is still running (no crash), and no traceback
appeared in its output during the wait (Step 2 backgrounded it with `&`, so its output
prints to this shell's terminal — review it directly).

- [ ] **Step 6: Reset the test schedule and stop the server**

```bash
curl -s -X PUT "http://127.0.0.1:8000/api/schedules/$DOMAIN" \
  -H "Content-Type: application/json" \
  -d '{"enabled": false, "frequency": "daily", "time_of_day": "02:00", "day_of_week": null}'
lsof -ti:8000 -sTCP:LISTEN | xargs -r kill
```

(Resets the test domain back to disabled so this smoke test doesn't leave a stray enabled
schedule with an odd time behind in the shared local database.)

- [ ] **Step 7: Fix anything broken, then commit any fixes**

If any step failed, diagnose against the actual error output, fix the specific module,
rerun the failing step until green, then:

```bash
git add -A
git commit -m "Fix issues found in in-app scheduler live smoke test"
```

If everything passed, there's nothing to commit for this task — it's verification-only.

---

## Self-Review Notes

- **Spec coverage:** storage (Task 1), CRUD queries (Task 2), pure due-check logic (Task
  3), single-site CLI support (Task 4), single-site job trigger (Task 5), the background
  loop itself (Task 6), API + lifespan wiring (Task 7), UI (Task 8), docs (Task 9), live
  verification (Task 10) — every section of the design spec maps to a task.
- **No new dependencies** anywhere in this plan — `pydantic` is already a transitive
  FastAPI dependency, used directly rather than adding `croniter` or similar; scheduler
  tests use `asyncio.run(...)` directly rather than adding `pytest-asyncio`.
- **Single-run-at-a-time constraint preserved and reused, not reimplemented:**
  `scheduler_tick` calls the SAME `runs.start_run` (with the SAME atomic busy-check from
  the earlier bug-fix pass) the manual "Run Audit" button already uses — no new
  concurrency-control code was written for this feature.
- **Backward compatibility checked:** `start_run`'s new `domain` parameter is optional and
  defaults to `None` (omitting it reproduces today's exact subprocess argv);
  `run_audit.py`'s `--domain` flag is optional (omitting it reproduces today's exact
  "audit every configured site" behavior); `lifespan`'s new scheduler task is additive to
  the existing `init_db` call, not a replacement.
- **No placeholders:** every code block is complete, runnable code.
