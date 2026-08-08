# Bug-fix Pass — Design Spec

Date: 2026-08-09
Status: Approved for implementation

## Purpose

First of four sub-projects requested in one ask ("fix everything and implement everything
left"): bug fixes / gaps → Flow C (crawl depth) → scheduling → Flow B (paid API). This spec
covers only the bug-fix pass — five isolated, low-risk fixes across the CLI (`src/`) and
web backend (`web/backend/`) codebases, all previously identified and deferred during prior
reviews. No new features, no external dependencies, no cost implications.

## Fixes

### 1. SQLite lock contention between CLI writer and web reader

**Problem:** `web/backend/db_queries.py` opens plain read connections against
`audit_history.db` with no timeout. If a `python run_audit.py` write (or a web-triggered
run) is mid-insert while the web UI polls `/api/sites`, the read can raise
`sqlite3.OperationalError: database is locked` under SQLite's default rollback-journal
mode, surfacing as an uncaught 500.

**Fix:** `src/db.py`'s `init_db` adds `conn.execute("PRAGMA journal_mode=WAL")` after
creating the schema — WAL mode lets readers and the writer proceed concurrently without
blocking each other, which is the correct fix for this access pattern (one writer,
occasional readers). As defense-in-depth, every `sqlite3.connect(db_path)` call in
`src/db.py` and `web/backend/db_queries.py` gains `timeout=10` (SQLite's busy-wait before
raising, in seconds) so a rare contention window degrades to a short wait instead of an
immediate error.

**Files:** `src/db.py`, `web/backend/db_queries.py`.

### 2. `User-agent: *` wildcard ignored in AI-crawler robots.txt parsing

**Problem:** `parse_robots_for_ai_crawlers` only inspects a block whose `User-agent:` line
names the crawler exactly (e.g. `GPTBot`). A robots.txt with `User-agent: *` /
`Disallow: /` and no GPTBot-specific block reports GPTBot as `"unmentioned"`, when real
crawlers (and the standard robots.txt fallback rule) treat it as blocked.

**Fix:** for each of the six tracked crawlers, if no named block exists, fall back to
checking the `*` block: `"disallowed"` if it blocks the root, `"allowed"` if it doesn't.
`"unmentioned"` now fires only when neither a named block nor a wildcard block exists in
the file at all.

**Files:** `src/ai_readiness.py`.

### 3. Sitemap-index files miscounted as empty urlsets

**Problem:** `validate_sitemap` counts any `<loc>`-suffixed tag as a page URL, regardless
of whether the root element is `<urlset>` (a page listing) or `<sitemapindex>` (a list of
*other* sitemap files — standard for large sites). A sitemapindex-only site's `<loc>`
entries point at sub-sitemaps, not pages, so `url_count` reports the sub-sitemap count as
if it were the page count — and worse, `score_ai_readiness` deducts 10 points for "0 URLs"
on a sitemapindex whose sub-sitemaps were never fetched (out of scope — see below), because
today's counting doesn't even distinguish the two cases clearly enough to avoid a bogus
zero in edge cases.

**Fix:** `validate_sitemap` detects the root element's local name (namespace-stripped):
`urlset` → existing behavior (`url_count` = page `<url><loc>` entries). `sitemapindex` →
new `is_index: True` field; `url_count` reports the count of `<sitemap><loc>` entries
(sub-sitemap files) rather than being silently wrong about what it's counting.
`score_ai_readiness` (`src/report.py`) skips the "-10 if `url_count == 0`" deduction when
`is_index` is true — an index legitimately has zero *direct* page entries; that's not the
same as an empty sitemap. Recursively fetching and counting each sub-sitemap's pages is out
of scope for this fix (would require network calls from a currently-pure function) —
`is_index` being reported at all, and not penalized as empty, is the actual bug being
fixed.

**Files:** `src/ai_readiness.py`, `src/report.py`.

### 4. TOCTOU race between the busy-check and job registration in `runs.py`

**Problem:** `start_run` calls `is_busy()` (acquires and releases `_lock`), then — if not
busy — spawns the subprocess and registers the job (a second, separate `_lock`
acquisition). Two near-simultaneous `POST /api/runs` calls can both observe "not busy"
before either registers, spawning two concurrent `run_audit.py` processes writing to the
same database.

**Fix:** collapse the check and the "reserve this slot" step into one atomic critical
section: acquire `_lock` once, check busy, and if not busy immediately insert a job entry
with `status: "running"` (a placeholder, `process: None`) before releasing the lock. Spawn
`subprocess.Popen` afterward (outside the lock, since it's a slow-ish syscall and doesn't
need to be serialized), then re-acquire the lock briefly to attach the real process handle
to the already-registered job entry before starting the pump thread.

**Files:** `web/backend/runs.py`.

### 5. No test for the SPA catch-all's `/api/*`-exclusion branch

**Problem:** `main.py`'s catch-all route (added in the prior final-review fix wave) checks
`full_path.startswith("api/")` and 404s instead of serving `index.html` for unmatched API
paths — this logic was verified live via `curl` during that fix wave but has no automated
regression test.

**Fix:** add a test to `tests/test_main_api.py` hitting a genuinely undefined path under
`/api/` (e.g. `/api/does-not-exist`) and asserting a 404 JSON response, not a 200 HTML
response.

**Files:** `tests/test_main_api.py`.

## Testing

Each fix gets its own test (or an updated existing test where the fix changes documented
behavior — fixes 2 and 3 both change the shape/semantics of existing function outputs, so
their existing tests need updating alongside new coverage for the new behavior). No live
network calls, no live subprocess calls — same no-live-I/O testing philosophy as every
prior task in this codebase.

## Out of scope

- Recursively resolving sitemapindex sub-sitemaps to get a true page count (network I/O,
  a real feature, not a bug fix).
- Any change to `run_audit.py`'s CLI behavior beyond what fixes 1-3 require.
- Flow C, scheduling, Flow B — separate sub-projects per the decomposition already agreed.
