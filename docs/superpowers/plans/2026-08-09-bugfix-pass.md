# Bug-fix Pass Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix five isolated, previously-deferred bugs across the CLI (`src/`) and web
backend (`web/backend/`) — SQLite lock contention, robots.txt wildcard fallback, sitemap-
index miscounting, a TOCTOU race in the run-trigger, and a missing regression test.

**Architecture:** No new modules, no new dependencies. Each fix touches 1-2 existing files
with a small, targeted change plus test coverage (new tests, or updated existing tests
where a fix changes documented output shape/semantics).

**Tech Stack:** Same as the existing project — Python 3.11+, sqlite3 (stdlib),
`xml.etree.ElementTree` (stdlib), pytest, FastAPI TestClient.

## Global Constraints

- No behavior changes beyond what each fix's spec section describes — this is a bug-fix
  pass, not a refactor. Don't touch code outside the five described areas.
- Every fix ships with a test that would have failed before the fix and passes after.
- No live network calls, no live subprocess calls in any test — same as every existing
  test in this codebase.
- All commands run from the repo root (`/Users/samyak-dev/Development/SEO-Optimisation`)
  with the existing venv activated (`source venv/bin/activate`) — no new venv, no new
  dependencies to install.
- Spec: `docs/superpowers/specs/2026-08-09-bugfix-pass-design.md`.

---

## File Structure

No new files except one new test file:

```
src/
  db.py               (modified: Task 1)
  ai_readiness.py      (modified: Tasks 2, 3)
  report.py            (modified: Task 3)
web/backend/
  db_queries.py         (modified: Task 1)
  runs.py                (modified: Task 4)
tests/
  test_db_queries.py     (no changes — existing tests unaffected)
  test_ai_readiness.py    (modified: Tasks 2, 3)
  test_report.py           (NEW: Task 3)
  test_runs.py               (modified: Task 4)
  test_main_api.py            (modified: Task 5)
```

---

### Task 1: SQLite WAL mode + connect timeouts

**Files:**
- Modify: `src/db.py`
- Modify: `web/backend/db_queries.py`

**Interfaces:** No signature changes — `init_db`, `insert_run`, `get_history`,
`list_sites_with_latest_scores`, `get_site_detail`, `list_all_issues` all keep their
existing signatures. This task only changes how each opens its SQLite connection.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_db.py  (NEW file — src/db.py currently has no dedicated test file;
# this creates one, scoped to just this fix)
import sqlite3

from src.db import init_db


def test_init_db_enables_wal_mode(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.close()
    assert mode.lower() == "wal"


def test_init_db_uses_connect_timeout(tmp_path, monkeypatch):
    import src.db as db_module

    real_connect = db_module.sqlite3.connect
    calls = []

    def spy_connect(*args, **kwargs):
        calls.append(kwargs)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(db_module.sqlite3, "connect", spy_connect)
    db_path = str(tmp_path / "test2.db")

    init_db(db_path)

    assert calls[0].get("timeout") == 10
```

```python
# append to tests/test_db_queries.py
def test_list_sites_with_latest_scores_uses_connect_timeout(seeded_db, monkeypatch):
    import web.backend.db_queries as db_queries_module

    real_connect = db_queries_module.sqlite3.connect
    calls = []

    def spy_connect(*args, **kwargs):
        calls.append(kwargs)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(db_queries_module.sqlite3, "connect", spy_connect)

    list_sites_with_latest_scores(seeded_db, [{"domain": "audited.com", "display_name": "Audited Co"}])

    assert calls[0].get("timeout") == 10
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db.py tests/test_db_queries.py -k "wal_mode or connect_timeout" -v`
Expected: FAIL — `test_init_db_enables_wal_mode` fails because `journal_mode` defaults to
`"delete"`, not `"wal"`; both `connect_timeout` tests fail because `calls[0].get("timeout")`
is `None` (no `timeout` kwarg passed today).

- [ ] **Step 3: Fix `src/db.py`**

Change `init_db`:

```python
def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(SCHEMA)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
    finally:
        conn.close()
```

Change `insert_run`'s connection line from `conn = sqlite3.connect(db_path)` to
`conn = sqlite3.connect(db_path, timeout=10)`.

Change `get_history`'s connection line from `conn = sqlite3.connect(db_path)` to
`conn = sqlite3.connect(db_path, timeout=10)`.

- [ ] **Step 4: Fix `web/backend/db_queries.py`**

In each of the three functions (`list_sites_with_latest_scores`, `get_site_detail`,
`list_all_issues`), change `conn = sqlite3.connect(db_path)` to
`conn = sqlite3.connect(db_path, timeout=10)`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_db.py tests/test_db_queries.py -v`
Expected: PASS (all tests in both files, including the pre-existing ones — this confirms
the timeout addition doesn't change any function's return value).

- [ ] **Step 6: Commit**

```bash
git add src/db.py web/backend/db_queries.py tests/test_db.py tests/test_db_queries.py
git commit -m "Enable WAL mode and add connect timeouts to fix SQLite lock contention"
```

---

### Task 2: robots.txt wildcard fallback

**Files:**
- Modify: `src/ai_readiness.py`
- Modify: `tests/test_ai_readiness.py`

**Interfaces:** `parse_robots_for_ai_crawlers(robots_txt: str) -> dict` keeps its existing
signature and return shape (`{crawler_name: "allowed" | "disallowed" | "unmentioned"}`) —
only the logic determining which value each crawler gets changes.

- [ ] **Step 1: Update the existing test's assertions and add new tests**

The existing `test_parse_robots_for_ai_crawlers` test's `ROBOTS_TXT` fixture has a
`User-agent: *` block with `Disallow: /private/` (doesn't block root). Under the fix, the
four crawlers not named explicitly now fall back to that wildcard block, which permits the
root, so they become `"allowed"` instead of `"unmentioned"`. Update the assertions:

```python
# in tests/test_ai_readiness.py, replace the body of test_parse_robots_for_ai_crawlers:
def test_parse_robots_for_ai_crawlers():
    result = parse_robots_for_ai_crawlers(ROBOTS_TXT)

    assert result["GPTBot"] == "disallowed"
    assert result["ClaudeBot"] == "allowed"
    assert result["PerplexityBot"] == "allowed"
    assert result["Google-Extended"] == "allowed"
    assert result["CCBot"] == "allowed"
    assert result["OAI-SearchBot"] == "allowed"
```

Add two new tests demonstrating the actual fix:

```python
# append to tests/test_ai_readiness.py
WILDCARD_BLOCKS_ALL_ROBOTS_TXT = """
User-agent: *
Disallow: /
"""


def test_parse_robots_for_ai_crawlers_falls_back_to_wildcard_disallow():
    result = parse_robots_for_ai_crawlers(WILDCARD_BLOCKS_ALL_ROBOTS_TXT)

    for ua in ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot", "OAI-SearchBot"]:
        assert result[ua] == "disallowed"


def test_parse_robots_for_ai_crawlers_truly_unmentioned_with_no_wildcard():
    robots_txt = "User-agent: SomeOtherBot\nDisallow: /\n"

    result = parse_robots_for_ai_crawlers(robots_txt)

    for ua in ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot", "OAI-SearchBot"]:
        assert result[ua] == "unmentioned"
```

- [ ] **Step 2: Run tests to verify the new/updated ones fail**

Run: `pytest tests/test_ai_readiness.py -k "parse_robots" -v`
Expected: `test_parse_robots_for_ai_crawlers` FAILs (currently returns `"unmentioned"` for
the 4 non-named crawlers, test now expects `"allowed"`);
`test_parse_robots_for_ai_crawlers_falls_back_to_wildcard_disallow` FAILs (currently
returns `"unmentioned"` for all 6, expected `"disallowed"`);
`test_parse_robots_for_ai_crawlers_truly_unmentioned_with_no_wildcard` PASSes already
(this one doesn't exercise the fix — no wildcard block exists in its input — confirm it
passes both before and after, it's here as a guard against over-fixing).

- [ ] **Step 3: Fix `parse_robots_for_ai_crawlers` in `src/ai_readiness.py`**

Replace the function body:

```python
def parse_robots_for_ai_crawlers(robots_txt: str) -> dict:
    blocks = _parse_robots_blocks(robots_txt)
    result = {}
    for ua in AI_CRAWLER_USER_AGENTS:
        key = ua.lower()
        directives = blocks.get(key)
        if directives is None:
            directives = blocks.get("*")
            if directives is None:
                result[ua] = "unmentioned"
                continue
        blocks_everything = any(d == "disallow" and path in ("/", "") for d, path in directives)
        result[ua] = "disallowed" if blocks_everything else "allowed"
    return result
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_ai_readiness.py -v`
Expected: PASS (all tests in file — including `test_parse_robots_for_ai_crawlers_grouped_user_agents`
from the earlier fix wave, which doesn't use a wildcard block and is unaffected).

- [ ] **Step 5: Commit**

```bash
git add src/ai_readiness.py tests/test_ai_readiness.py
git commit -m "Fall back to User-agent: * when a crawler has no named robots.txt rule"
```

---

### Task 3: sitemap-index detection

**Files:**
- Modify: `src/ai_readiness.py`
- Modify: `src/report.py`
- Modify: `tests/test_ai_readiness.py`
- Create: `tests/test_report.py`

**Interfaces:** `validate_sitemap(sitemap_xml: str) -> dict` gains a new key, `is_index:
bool`, in its return dict — existing keys (`valid`, `url_count`, `error`) are unchanged.
`score_ai_readiness(js_shell_result: dict, robots_result: dict, sitemap_result: dict) ->
float` keeps its signature; it now reads `sitemap_result.get("is_index", False)`.

- [ ] **Step 1: Write the failing tests**

```python
# append to tests/test_ai_readiness.py
SITEMAPINDEX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap1.xml</loc></sitemap>
  <sitemap><loc>https://example.com/sitemap2.xml</loc></sitemap>
</sitemapindex>"""


def test_validate_sitemap_detects_sitemapindex():
    result = validate_sitemap(SITEMAPINDEX_XML)

    assert result["valid"] is True
    assert result["is_index"] is True
    assert result["url_count"] == 2


def test_validate_sitemap_urlset_is_not_index():
    result = validate_sitemap(VALID_SITEMAP)

    assert result["is_index"] is False
```

```python
# tests/test_report.py (NEW file)
from src.report import score_ai_readiness

CLEAN_ROBOTS = {
    "GPTBot": "unmentioned",
    "ClaudeBot": "unmentioned",
    "PerplexityBot": "unmentioned",
    "Google-Extended": "unmentioned",
    "CCBot": "unmentioned",
    "OAI-SearchBot": "unmentioned",
}


def test_score_ai_readiness_no_penalty_for_sitemapindex_with_zero_direct_urls():
    js_shell = {"is_js_shell": False}
    sitemap = {"valid": True, "url_count": 0, "error": None, "is_index": True}

    score = score_ai_readiness(js_shell, CLEAN_ROBOTS, sitemap)

    assert score == 100.0


def test_score_ai_readiness_still_penalizes_genuinely_empty_urlset():
    js_shell = {"is_js_shell": False}
    sitemap = {"valid": True, "url_count": 0, "error": None, "is_index": False}

    score = score_ai_readiness(js_shell, CLEAN_ROBOTS, sitemap)

    assert score == 90.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_ai_readiness.py tests/test_report.py -k "sitemapindex or is_index or ai_readiness" -v`
Expected: `test_validate_sitemap_detects_sitemapindex` and `test_validate_sitemap_urlset_is_not_index`
FAIL with `KeyError: 'is_index'`. `test_score_ai_readiness_no_penalty_for_sitemapindex_with_zero_direct_urls`
FAILs (currently scores 90.0, not 100.0, because `is_index` isn't read).
`test_score_ai_readiness_still_penalizes_genuinely_empty_urlset` PASSes already (guard
against over-fixing — a genuine empty urlset must still lose the 10 points).

- [ ] **Step 3: Fix `validate_sitemap` in `src/ai_readiness.py`**

Replace the function body:

```python
def validate_sitemap(sitemap_xml: str) -> dict:
    try:
        root = ET.fromstring(sitemap_xml)
    except ET.ParseError as exc:
        return {"valid": False, "url_count": 0, "error": str(exc), "is_index": False}

    root_tag = root.tag.rsplit("}", 1)[-1]
    is_index = root_tag == "sitemapindex"
    url_count = sum(1 for el in root.iter() if el.tag.endswith("}loc") or el.tag == "loc")
    return {"valid": True, "url_count": url_count, "error": None, "is_index": is_index}
```

- [ ] **Step 4: Fix `score_ai_readiness` in `src/report.py`**

Change the sitemap deduction branch:

```python
    if not sitemap_result["valid"]:
        score -= 20
    elif sitemap_result["url_count"] == 0 and not sitemap_result.get("is_index", False):
        score -= 10
```

(This replaces the existing `elif sitemap_result["url_count"] == 0: score -= 10` line —
same structure, just adds the `is_index` guard.)

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_ai_readiness.py tests/test_report.py -v`
Expected: PASS (all tests in both files).

- [ ] **Step 6: Commit**

```bash
git add src/ai_readiness.py src/report.py tests/test_ai_readiness.py tests/test_report.py
git commit -m "Detect sitemapindex files, don't penalize them as empty urlsets"
```

---

### Task 4: TOCTOU fix in `runs.py`

**Files:**
- Modify: `web/backend/runs.py`
- Modify: `tests/test_runs.py`

**Interfaces:** `start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports",
cwd: str | None = None) -> str` keeps its signature and still raises `RuntimeError` when
busy — only the internal ordering of the busy-check, job registration, and subprocess spawn
changes. `is_busy()` keeps its existing signature and behavior (still usable standalone);
`start_run` no longer calls it, inlining an equivalent check inside its own lock
acquisition instead.

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_runs.py
def test_start_run_second_call_raises_before_first_pump_starts(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)

    mock_thread = MagicMock()
    mock_thread_class = MagicMock(return_value=mock_thread)
    monkeypatch.setattr(runs.threading, "Thread", mock_thread_class)

    first_run_id = runs.start_run()

    assert runs._jobs[first_run_id]["status"] == "running"
    assert runs._jobs[first_run_id]["process"] is mock_process

    with pytest.raises(RuntimeError):
        runs.start_run()
```

This test doesn't reproduce a true race under concurrent load (that's inherently
non-deterministic to test reliably) — it verifies the refactored ordering is correct: the
job is registered as `"running"` immediately, the real process gets attached to that same
job entry after `Popen` returns, and a second call correctly still raises.

- [ ] **Step 2: Run test to verify it passes already, then confirm the refactor doesn't break it**

Run: `pytest tests/test_runs.py -k second_call_raises -v`
Expected: PASS even before the fix (the current code's separate `is_busy()` + register
sequence still produces this externally-observable behavior in a non-concurrent test) —
this is expected, since the bug is about a race window that a sequential test can't
exercise. The real value of this task is the refactor itself (Step 3) plus this test
guarding that the refactor doesn't change `start_run`'s observable single-threaded
behavior. Proceed to Step 3 regardless of this result.

- [ ] **Step 3: Refactor `start_run` in `web/backend/runs.py`** for atomic check-and-reserve

Replace the function body:

```python
def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None) -> str:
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

    try:
        process = subprocess.Popen(
            [sys.executable, "run_audit.py", "--sites", sites_path, "--out", out_dir],
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except Exception:
        # Popen itself failed (bad interpreter path, permissions, etc.) — the job was
        # already reserved as "running" above; without this cleanup it would stay stuck
        # that way forever, permanently blocking every future start_run call.
        with _lock:
            del _jobs[run_id]
        raise

    with _lock:
        _jobs[run_id]["process"] = process

    thread = threading.Thread(target=_pump_output, args=(run_id,), daemon=True)
    thread.start()
    return run_id
```

Leave `is_busy()` as-is (unused by `start_run` now, but kept as a standalone helper — no
other code in the codebase currently calls it, so this is a safe no-op removal of an
internal call, not a public API change).

- [ ] **Step 4: Run the full test file to verify everything passes**

Run: `pytest tests/test_runs.py -v`
Expected: PASS (all tests in file, including the pre-existing `test_start_run_raises_when_busy`,
`test_start_run_constructs_correct_command_and_registers_job`, and the new
`test_start_run_second_call_raises_before_first_pump_starts`).

- [ ] **Step 5: Commit**

```bash
git add web/backend/runs.py tests/test_runs.py
git commit -m "Make busy-check and job registration atomic in start_run to close TOCTOU race"
```

---

### Task 5: catch-all `/api/*`-exclusion regression test

**Files:**
- Modify: `tests/test_main_api.py`

**Interfaces:** No production code changes — this task only adds test coverage for
existing, already-shipped behavior in `web/backend/main.py`'s `serve_spa` catch-all route.

- [ ] **Step 1: Write the test**

```python
# append to tests/test_main_api.py
def test_undefined_api_path_returns_404_not_index_html():
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")
```

No `temp_env` fixture needed — this route never touches `DB_PATH`/`SITES_CONFIG_PATH`.

- [ ] **Step 2: Run the test**

Run: `pytest tests/test_main_api.py -k undefined_api_path -v`
Expected: PASS immediately — this is existing, already-correct behavior from the prior
final-review fix wave; this step confirms it, it doesn't fix anything. If it unexpectedly
FAILs, that's a real regression to investigate and fix in `web/backend/main.py`'s
`serve_spa` function before proceeding — don't just adjust the test to match broken
behavior.

- [ ] **Step 3: Run the full test file to confirm no regressions**

Run: `pytest tests/test_main_api.py -v`
Expected: PASS (all tests in file).

- [ ] **Step 4: Commit**

```bash
git add tests/test_main_api.py
git commit -m "Add regression test for catch-all route's /api/* exclusion"
```

---

### Task 6: Full-suite verification

**Files:** none created — this task verifies the whole bug-fix pass together.

**Interfaces:** none new.

- [ ] **Step 1: Run the complete test suite**

```bash
source venv/bin/activate
pytest -v
```

Expected: all tests pass — the original 12 CLI tests, the 19 web backend tests (18 from
the prior build + the new catch-all test from Task 5), plus every new test from Tasks 1-4
(`test_db.py`'s 2 tests, `test_ai_readiness.py`'s 3 new/updated, `test_report.py`'s 2 new,
`test_runs.py`'s 1 new, `test_db_queries.py`'s 1 new) — 0 failures.

- [ ] **Step 2: Manual sanity check of the WAL mode fix against the real database** (if
  `audit_history.db` exists from a prior run in this checkout; if it doesn't, skip this
  step and note it in the report — Task 1's automated test already covers this on a fresh
  temp database)

```bash
python3 -c "
import sqlite3
if __import__('os').path.exists('audit_history.db'):
    conn = sqlite3.connect('audit_history.db')
    mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
    print('journal_mode:', mode)
    conn.close()
else:
    print('no audit_history.db in this checkout, skipping')
"
```

- [ ] **Step 3: Fix anything broken, then commit any fixes** (if everything passed, there's
  nothing to commit for this task — it's a verification-only task)

```bash
git add -A
git commit -m "Fix issues found in bug-fix pass full-suite verification"
```

---

## Self-Review Notes

- **Spec coverage:** all five fixes from the design spec map 1:1 to Tasks 1-5, each with
  its own test-first verification. Task 6 is the whole-suite integration check, matching
  the pattern of every prior plan in this project.
- **No placeholders:** every code block is complete, runnable code — no "add appropriate
  handling" or similar.
- **Backward compatibility checked:** Task 1 changes connection internals only, no
  signature/return changes. Task 2 changes `parse_robots_for_ai_crawlers`'s *output values*
  for previously-`"unmentioned"` cases (this is the intended fix, not accidental breakage —
  callers in `run_audit.py`/`report.py` already treat the three states generically, no
  code assumes `"unmentioned"` specifically beyond the scoring deduction count, which only
  counts `"disallowed"`). Task 3 adds a new dict key (`is_index`) without removing/renaming
  existing keys, and `score_ai_readiness` uses `.get("is_index", False)` so any caller
  still passing the old three-key shape (there are none left after this task, but
  defensively) doesn't crash. Task 4 preserves `start_run`'s external contract exactly
  (same signature, same exception, same return type).
