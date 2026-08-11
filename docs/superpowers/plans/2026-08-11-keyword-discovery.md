# Keyword Discovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add keyword discovery as a fourth Flow B (DataForSEO) data type — given a site's
existing `target_keywords` as seeds, fetch related keyword ideas with search volume and
competition level, bundled into the existing paid Flow B run.

**Architecture:** Follows the exact pattern the other three Flow B data types
(`rank_tracking`, `keyword_gap`, `backlinks`) already use end to end: a fetch function in
`src/dataforseo.py`, a `keyword_ideas` SQLite table, a persist/read function in
`web/backend/flowb_queries.py`, wiring into the existing `/api/flow-b/run/{domain}` and
`/api/flow-b/estimate/{domain}` endpoints, and a fourth section in the Competitive page.

**Tech Stack:** Python (FastAPI backend, `requests` for the DataForSEO HTTP calls), SQLite,
React/TypeScript frontend.

## Global Constraints

- Seed source is the existing `target_keywords` site-config field — no new YAML field.
- Bundled into the existing `POST /api/flow-b/run/{domain}` call — no new endpoint, no
  second paid-confirm flow.
- Per-idea fields stored: `keyword`, `search_volume`, `competition_level` — matches the
  minimal-field convention the other Flow B tables already use.
- Cost is a flat per-call constant (`KEYWORD_IDEAS_COST_PER_CALL`), only added to the
  estimate when `target_keywords` is non-empty — not per-seed-keyword.
- No live DataForSEO calls in any automated test. No real DataForSEO account is configured
  in this environment; the live verification step confirms Flow B's graceful "not
  configured" behavior, not an actual paid API call.
- `fetch_keyword_ideas` follows the same best-effort contract as the other three fetchers:
  total request failure returns `None`; an empty seed list returns `[]` immediately with no
  network call.

---

### Task 1: `src/dataforseo.py` — `fetch_keyword_ideas` and cost estimate

**Files:**
- Modify: `src/dataforseo.py`
- Test: `tests/test_dataforseo.py`

**Interfaces:**
- Produces: `fetch_keyword_ideas(seed_keywords: list[str], login: str, password: str) ->
  list[dict] | None` — each dict `{"keyword": str, "search_volume": int | None,
  "competition_level": str | None}`. Consumed by Task 4 (`web/backend/main.py`).
- Modifies: `estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) ->
  float` — return value now includes `KEYWORD_IDEAS_COST_PER_CALL` when `target_keywords`
  is non-empty. Signature unchanged; existing callers (`web/backend/main.py`'s
  `api_flow_b_estimate`) need no code change, only their expected values shift.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dataforseo.py` (add `fetch_keyword_ideas` to the existing import line at
the top of the file, alongside `fetch_backlinks_summary`, `fetch_keyword_gap`,
`fetch_rank_tracking`, `estimate_flow_b_cost`):

```python
def test_fetch_keyword_ideas_empty_seed_returns_empty_list():
    assert fetch_keyword_ideas([], "user", "pass") == []


def test_fetch_keyword_ideas_parses_search_volume_and_competition():
    ideas_response = _mock_response({"tasks": [{"result": [
        {"keyword": "widget repair", "keyword_info": {"search_volume": 320, "competition_level": "LOW"}},
        {"keyword": "widget cleaning", "keyword_info": {"search_volume": 90, "competition_level": "MEDIUM"}},
    ]}]})
    with patch("src.dataforseo.requests.post", return_value=ideas_response) as mock_post:
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result == [
        {"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"},
        {"keyword": "widget cleaning", "search_volume": 90, "competition_level": "MEDIUM"},
    ]
    assert mock_post.call_args.kwargs["auth"] == ("user", "pass")


def test_fetch_keyword_ideas_missing_keyword_info_yields_none_fields():
    ideas_response = _mock_response({"tasks": [{"result": [
        {"keyword": "widget repair"},
    ]}]})
    with patch("src.dataforseo.requests.post", return_value=ideas_response):
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result == [{"keyword": "widget repair", "search_volume": None, "competition_level": None}]


def test_fetch_keyword_ideas_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result is None
```

Update the existing cost test (it currently asserts a value that will change once
`KEYWORD_IDEAS_COST_PER_CALL` is added, since its `target_keywords` argument is non-empty):

```python
def test_estimate_flow_b_cost_combines_keyword_and_competitor_counts():
    cost = estimate_flow_b_cost(["a", "b", "c"], ["comp1"])
    assert cost == pytest.approx(3 * 0.006 + 1 * 0.02 + 0.02 + 0.05)
```

Add a new test for the empty-`target_keywords` case (no keyword-ideas cost added):

```python
def test_estimate_flow_b_cost_omits_keyword_ideas_cost_when_no_target_keywords():
    cost = estimate_flow_b_cost([], ["comp1"])
    assert cost == pytest.approx(1 * 0.02 + 0.02)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dataforseo.py -v`
Expected: FAIL — `ImportError: cannot import name 'fetch_keyword_ideas'` (the new tests),
and the updated cost assertion FAILs against the old `estimate_flow_b_cost` value (the
value it computes today is `3*0.006 + 1*0.02 + 0.02` — no `0.05` term yet).

- [ ] **Step 3: Write the implementation**

In `src/dataforseo.py`, add the new cost constant alongside the existing three (after
`BACKLINKS_SUMMARY_COST = 0.02`):

```python
KEYWORD_IDEAS_COST_PER_CALL = 0.05
```

Add `fetch_keyword_ideas` after `fetch_keyword_gap` and before `fetch_backlinks_summary`:

```python
def fetch_keyword_ideas(seed_keywords: list[str], login: str, password: str) -> list[dict] | None:
    if not seed_keywords:
        return []

    response = _post(
        "dataforseo_labs/google/keyword_ideas/live",
        [{"keywords": seed_keywords, "location_code": LOCATION_CODE_US, "language_code": LANGUAGE_CODE_EN}],
        login, password,
    )
    result = _first_task_result(response)
    if result is None:
        return None

    ideas = []
    for item in result:
        keyword_info = item.get("keyword_info") or {}
        ideas.append({
            "keyword": item.get("keyword"),
            "search_volume": keyword_info.get("search_volume"),
            "competition_level": keyword_info.get("competition_level"),
        })
    return ideas
```

Update `estimate_flow_b_cost` (replace the whole function):

```python
def estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) -> float:
    keyword_ideas_cost = KEYWORD_IDEAS_COST_PER_CALL if target_keywords else 0.0
    return round(
        len(target_keywords) * RANK_TRACKING_COST_PER_KEYWORD
        + len(competitors) * KEYWORD_GAP_COST_PER_COMPETITOR
        + BACKLINKS_SUMMARY_COST
        + keyword_ideas_cost,
        4,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dataforseo.py -v`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add src/dataforseo.py tests/test_dataforseo.py
git commit -m "Add fetch_keyword_ideas and its cost to Flow B"
```

---

### Task 2: `src/db.py` — `keyword_ideas` table

**Files:**
- Modify: `src/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Produces: a `keyword_ideas` table (columns: `id`, `domain`, `keyword`, `search_volume`,
  `competition_level`, `checked_at`), created by `init_db`. Consumed by Task 3
  (`web/backend/flowb_queries.py`).

- [ ] **Step 1: Write the failing test**

Add to `tests/test_db.py`, following the existing `test_init_db_creates_keyword_gaps_table`
pattern immediately after it:

```python
def test_init_db_creates_keyword_ideas_table(tmp_path):
    db_path = str(tmp_path / "test_keyword_ideas.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_ideas" in tables
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db.py::test_init_db_creates_keyword_ideas_table -v`
Expected: FAIL — `AssertionError: assert 'keyword_ideas' in {...}` (table doesn't exist yet)

- [ ] **Step 3: Write the implementation**

In `src/db.py`, add the new schema constant after `BACKLINK_SNAPSHOTS_SCHEMA` and before
`ADHOC_RUNS_SCHEMA`:

```python
KEYWORD_IDEAS_SCHEMA = """
CREATE TABLE IF NOT EXISTS keyword_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    search_volume INTEGER,
    competition_level TEXT,
    checked_at TEXT NOT NULL
);
"""
```

In `init_db`, add `conn.execute(KEYWORD_IDEAS_SCHEMA)` after the
`conn.execute(BACKLINK_SNAPSHOTS_SCHEMA)` line and before `conn.execute(ADHOC_RUNS_SCHEMA)`:

```python
def init_db(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute(SCHEMA)
        conn.execute(SCHEDULES_SCHEMA)
        conn.execute(KEYWORD_RANKS_SCHEMA)
        conn.execute(KEYWORD_GAPS_SCHEMA)
        conn.execute(BACKLINK_SNAPSHOTS_SCHEMA)
        conn.execute(KEYWORD_IDEAS_SCHEMA)
        conn.execute(ADHOC_RUNS_SCHEMA)
        # Must run before any DML on this connection -- PRAGMA journal_mode
        # can't change mid-transaction, so it stays first if this function grows later.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.commit()
    finally:
        conn.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db.py -v`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add src/db.py tests/test_db.py
git commit -m "Add keyword_ideas table"
```

---

### Task 3: `web/backend/flowb_queries.py` — persist and read keyword ideas

**Files:**
- Modify: `web/backend/flowb_queries.py`
- Test: `tests/test_flowb_queries.py`

**Interfaces:**
- Consumes: `keyword_ideas` table (Task 2).
- Produces: `persist_keyword_ideas(db_path: str, domain: str, results: list[dict],
  checked_at: str) -> None`. `get_latest_snapshot`'s return dict gains a `"keyword_ideas"`
  key (`list[dict] | None`). Consumed by Task 4 (`web/backend/main.py`).

- [ ] **Step 1: Write the failing tests**

Update the import block at the top of `tests/test_flowb_queries.py` to include the new
function:

```python
from web.backend.flowb_queries import (
    get_latest_snapshot,
    persist_backlinks_summary,
    persist_keyword_gap,
    persist_keyword_ideas,
    persist_rank_tracking,
)
```

Update the existing empty-snapshot test (it currently asserts an exact dict without the new
key — this is the same backward-compatible-field-addition update every prior score/field
addition in this codebase has needed):

```python
def test_get_latest_snapshot_empty_when_nothing_persisted(db_path):
    snapshot = get_latest_snapshot(db_path, "example.com")
    assert snapshot == {
        "rank_tracking": None, "keyword_gap": None, "backlinks": None,
        "keyword_ideas": None, "last_checked_at": None,
    }
```

Add new tests, following the existing `test_persist_and_read_keyword_gap` /
`test_get_latest_snapshot_only_returns_most_recent_run_for_keyword_gap` /
`test_get_latest_snapshot_scoped_to_domain_for_keyword_gap` pattern:

```python
def test_persist_and_read_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] == [
        {"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}
    ]


def test_get_latest_snapshot_only_returns_most_recent_run_for_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "old idea", "search_volume": 10, "competition_level": "LOW"}],
        "2026-08-01T10:00:00",
    )
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "new idea", "search_volume": 500, "competition_level": "HIGH"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] == [
        {"keyword": "new idea", "search_volume": 500, "competition_level": "HIGH"}
    ]


def test_get_latest_snapshot_scoped_to_domain_for_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "other.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] is None
```

Update the existing `last_checked_at`-max test to confirm keyword ideas also folds into the
max-of-all-timestamps computation (rename to reflect it's now across four types, and add a
keyword-ideas row with the latest timestamp):

```python
def test_get_latest_snapshot_last_checked_at_is_max_across_all_types(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "old", "position": 5}], "2026-08-01T00:00:00")
    persist_backlinks_summary(db_path, "example.com", {"referring_domains": 1, "total_backlinks": 2}, "2026-08-05T00:00:00")
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T00:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["last_checked_at"] == "2026-08-09T00:00:00"
```

Remove the old `test_get_latest_snapshot_last_checked_at_is_max_across_all_three_types`
test (replaced by the one above — same assertion intent, updated name and one more data
point to actually cover all four types, not three).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_flowb_queries.py -v`
Expected: FAIL — `ImportError: cannot import name 'persist_keyword_ideas'`, plus the updated
empty-snapshot assertion FAILs against the current `get_latest_snapshot` return shape
(missing the `keyword_ideas` key).

- [ ] **Step 3: Write the implementation**

In `web/backend/flowb_queries.py`, add `persist_keyword_ideas` after `persist_keyword_gap`
and before `persist_backlinks_summary`:

```python
def persist_keyword_ideas(db_path: str, domain: str, results: list[dict], checked_at: str) -> None:
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.executemany(
            "INSERT INTO keyword_ideas (domain, keyword, search_volume, competition_level, checked_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [(domain, r["keyword"], r["search_volume"], r["competition_level"], checked_at) for r in results],
        )
        conn.commit()
    finally:
        conn.close()
```

In `get_latest_snapshot`, add the keyword-ideas lookup after the `keyword_gap` block and
before the `backlinks_row` query, and fold its timestamp into the `timestamps` list, and add
the `"keyword_ideas"` key to the returned dict:

```python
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

        latest_ideas_check = conn.execute(
            "SELECT MAX(checked_at) FROM keyword_ideas WHERE domain = ?", (domain,)
        ).fetchone()[0]
        keyword_ideas = None
        if latest_ideas_check is not None:
            rows = conn.execute(
                "SELECT keyword, search_volume, competition_level FROM keyword_ideas "
                "WHERE domain = ? AND checked_at = ?",
                (domain, latest_ideas_check),
            ).fetchall()
            keyword_ideas = [dict(row) for row in rows]

        backlinks_row = conn.execute(
            "SELECT referring_domains, total_backlinks, checked_at FROM backlink_snapshots "
            "WHERE domain = ? ORDER BY checked_at DESC LIMIT 1",
            (domain,),
        ).fetchone()
        backlinks = dict(backlinks_row) if backlinks_row else None

        timestamps = [
            t for t in (latest_rank_check, latest_gap_check, latest_ideas_check, backlinks["checked_at"] if backlinks else None)
            if t is not None
        ]
        last_checked_at = max(timestamps) if timestamps else None

        return {
            "rank_tracking": rank_tracking,
            "keyword_gap": keyword_gap,
            "keyword_ideas": keyword_ideas,
            "backlinks": backlinks,
            "last_checked_at": last_checked_at,
        }
    finally:
        conn.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_flowb_queries.py -v`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add web/backend/flowb_queries.py tests/test_flowb_queries.py
git commit -m "Persist and read back keyword ideas in Flow B snapshots"
```

---

### Task 4: `web/backend/main.py` — wire keyword ideas into the Flow B run

**Files:**
- Modify: `web/backend/main.py`
- Test: `tests/test_main_api.py`

**Interfaces:**
- Consumes: `dataforseo.fetch_keyword_ideas` (Task 1), `flowb_queries.persist_keyword_ideas`
  (Task 3).
- Produces: `POST /api/flow-b/run/{domain}`'s JSON response gains a `"keyword_ideas"` key
  (same shape as `get_latest_snapshot`'s). `GET /api/flow-b/estimate/{domain}`'s
  `estimated_cost_usd` reflects the new cost term automatically (no code change needed
  there — it already calls `dataforseo.estimate_flow_b_cost`, updated in Task 1).

- [ ] **Step 1: Write the failing tests**

Update `test_flow_b_run_persists_and_returns_results` in `tests/test_main_api.py` to mock
and assert the new fetch (the `temp_env` fixture's `example.com` has no `target_keywords`
configured, so `fetch_keyword_ideas` receives an empty seed list and short-circuits to `[]`
with no network call — no mock is strictly required for it to run safely, but asserting the
field keeps the response contract locked down):

```python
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
    assert data["keyword_ideas"] == []

    history = client.get("/api/flow-b/history/example.com").json()
    assert history["rank_tracking"] == [{"keyword": "widgets", "position": 2}]
    assert history["backlinks"]["referring_domains"] == 5
    assert history["keyword_ideas"] == []
```

Add a new test confirming keyword ideas are fetched and persisted when `target_keywords` is
configured, following the existing `test_flow_b_estimate_handles_explicit_null_keywords_in_yaml`
pattern for building a custom sites config:

```python
def test_flow_b_run_fetches_and_persists_keyword_ideas_when_target_keywords_configured(temp_env, monkeypatch, tmp_path):
    _enable_flow_b(monkeypatch)

    sites_path = tmp_path / "sites_with_keywords.yaml"
    sites_path.write_text(
        "sites:\n"
        "  - domain: example.com\n"
        "    display_name: Example\n"
        "    extra_paths: []\n"
        "    banned_terms: []\n"
        "    target_keywords: [widgets]\n"
    )
    monkeypatch.setattr(main_module, "SITES_CONFIG_PATH", str(sites_path))

    monkeypatch.setattr(main_module.dataforseo, "fetch_rank_tracking", lambda *a, **k: [])
    monkeypatch.setattr(main_module.dataforseo, "fetch_keyword_gap", lambda *a, **k: [])
    monkeypatch.setattr(main_module.dataforseo, "fetch_backlinks_summary", lambda *a, **k: {"referring_domains": 1, "total_backlinks": 2})
    monkeypatch.setattr(
        main_module.dataforseo, "fetch_keyword_ideas",
        lambda *a, **k: [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
    )

    resp = client.post("/api/flow-b/run/example.com", json={"confirm": True})

    assert resp.status_code == 200
    data = resp.json()
    assert data["keyword_ideas"] == [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}]

    history = client.get("/api/flow-b/history/example.com").json()
    assert history["keyword_ideas"] == [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_main_api.py -v`
Expected: FAIL — `test_flow_b_run_persists_and_returns_results` FAILs on `assert
data["keyword_ideas"] == []` (`KeyError: 'keyword_ideas'`, the endpoint doesn't return this
key yet); the new test FAILs the same way.

- [ ] **Step 3: Write the implementation**

In `web/backend/main.py`'s `api_flow_b_run`, add the keyword-ideas fetch+persist block
after the existing `keyword_gap` block and before the `backlinks` block, and add
`"keyword_ideas": keyword_ideas` to the returned dict:

```python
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

    rank_tracking = dataforseo.fetch_rank_tracking(domain, site.get("target_keywords") or [], login, password)
    if rank_tracking:
        flowb_queries.persist_rank_tracking(DB_PATH, domain, rank_tracking, checked_at)

    keyword_gap = dataforseo.fetch_keyword_gap(domain, site.get("competitors") or [], login, password)
    if keyword_gap:
        flowb_queries.persist_keyword_gap(DB_PATH, domain, keyword_gap, checked_at)

    keyword_ideas = dataforseo.fetch_keyword_ideas(site.get("target_keywords") or [], login, password)
    if keyword_ideas:
        flowb_queries.persist_keyword_ideas(DB_PATH, domain, keyword_ideas, checked_at)

    backlinks = dataforseo.fetch_backlinks_summary(domain, login, password)
    if backlinks:
        flowb_queries.persist_backlinks_summary(DB_PATH, domain, backlinks, checked_at)

    return {"rank_tracking": rank_tracking, "keyword_gap": keyword_gap, "keyword_ideas": keyword_ideas, "backlinks": backlinks}
```

No change is needed to `api_flow_b_estimate` — it already calls
`dataforseo.estimate_flow_b_cost(target_keywords, competitors)`, whose return value already
reflects the new cost term as of Task 1.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_main_api.py -v`
Expected: all passed

- [ ] **Step 5: Commit**

```bash
git add web/backend/main.py tests/test_main_api.py
git commit -m "Wire keyword ideas into the Flow B run endpoint"
```

---

### Task 5: Frontend — Competitive page keyword ideas section

**Files:**
- Modify: `web/frontend/src/api.ts`
- Modify: `web/frontend/src/pages/Competitive.tsx`

**Interfaces:**
- Consumes: `POST /api/flow-b/run/{domain}` and `GET /api/flow-b/history/{domain}`'s
  `"keyword_ideas"` field (Task 4).
- Produces: `KeywordIdeaResult` type, `FlowBSnapshot.keyword_ideas` field — no other file
  consumes these (leaf of the dependency chain).

- [ ] **Step 1: Add the type to `web/frontend/src/api.ts`**

Add `KeywordIdeaResult` after `KeywordGapResult` and before `BacklinksSummary`:

```typescript
export interface KeywordIdeaResult {
  keyword: string
  search_volume: number | null
  competition_level: string | null
}
```

Update `FlowBSnapshot` to include the new field, matching the field order the backend
returns them in (`rank_tracking`, `keyword_gap`, `keyword_ideas`, `backlinks`):

```typescript
export interface FlowBSnapshot {
  rank_tracking: RankResult[] | null
  keyword_gap: KeywordGapResult[] | null
  keyword_ideas: KeywordIdeaResult[] | null
  backlinks: BacklinksSummary | null
  last_checked_at?: string | null
}
```

- [ ] **Step 2: Add the section to `web/frontend/src/pages/Competitive.tsx`**

Add a new "Keyword ideas" section after the existing "Keyword gap" block (the one ending
with `) : <p className="mb-4 text-sm italic text-slate-400">No data yet.</p>}` right before
the `<h3>Backlinks</h3>` line) and before the "Backlinks" section:

```tsx
              <h3 className="mb-2 text-sm font-semibold text-slate-700">Keyword ideas</h3>
              {snapshot?.keyword_ideas?.length ? (
                <div className="mb-4 overflow-hidden rounded-lg border border-slate-200">
                  <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-slate-600">
                      <tr><th className="px-3 py-2 text-left">Keyword</th><th className="px-3 py-2 text-left">Search volume</th><th className="px-3 py-2 text-left">Competition</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {snapshot.keyword_ideas.map((idea, i) => (
                        <tr key={i} className="hover:bg-slate-50">
                          <td className="px-3 py-2">{idea.keyword}</td>
                          <td className="px-3 py-2">{idea.search_volume ?? '—'}</td>
                          <td className="px-3 py-2">{idea.competition_level ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="mb-4 text-sm italic text-slate-400">No data yet.</p>}

```

- [ ] **Step 3: Type-check and build the frontend**

Run: `cd web/frontend && npm run build`
Expected: build succeeds with no TypeScript errors (this exercises `tsc -b` per
`package.json`'s existing `build` script, which will catch any type mismatch between the
new `KeywordIdeaResult` fields and how they're used in `Competitive.tsx`).

- [ ] **Step 4: Commit**

```bash
git add web/frontend/src/api.ts web/frontend/src/pages/Competitive.tsx
git commit -m "Add keyword ideas section to the Competitive page"
```

---

### Task 6: Live verification

No automated live-DataForSEO test exists or is expected — matches the module's own
docstring, which already states these endpoints have never been exercised against a real
account, and this environment has no DataForSEO credentials configured. This task confirms
the feature degrades correctly when unconfigured (the actual state of every environment
this branch will run in until someone sets real credentials) and that nothing regressed.

- [ ] **Step 1: Run the full backend test suite**

Run: `pytest -q`
Expected: all tests pass (every prior sub-project's tests + this one's new tests).

- [ ] **Step 2: Run `--doctor` and confirm Flow B still reports correctly**

```bash
source venv/bin/activate
python run_audit.py --sites config/sites.yaml --doctor
```
Expected: `[WARN] DataForSEO (Flow B): not configured -- Competitive data disabled` (this
environment has no DataForSEO credentials — this is the correct, expected state, not a
failure).

- [ ] **Step 3: Confirm the Competitive page still renders its graceful unconfigured state**

```bash
cd web/frontend && npm run build && cd ../..
source venv/bin/activate && uvicorn web.backend.main:app &
sleep 2
curl -s http://localhost:8000/api/flow-b/status
```
Expected: `{"enabled":false}` — confirms the backend change didn't accidentally alter the
enabled/disabled gate. Stop the server afterward (`kill %1` or equivalent). Opening
`http://localhost:8000/` in this state and clicking through to the Competitive page (if a
browser is available in this environment) should still show "Flow B is not configured" —
if no browser is available, the `/api/flow-b/status` check above is sufficient confirmation
that the page's conditional rendering path is unaffected, since `Competitive.tsx`'s only
gate on rendering the real (vs. unconfigured) view is that status flag.

- [ ] **Step 4: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
