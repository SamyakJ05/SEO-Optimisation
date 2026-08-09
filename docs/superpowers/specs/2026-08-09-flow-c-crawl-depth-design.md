# Flow C: Multi-page Crawl Depth — Design Spec

Date: 2026-08-09
Status: Approved for implementation

## Purpose

Second of four sub-projects requested in one ask ("fix everything and implement everything
left"): bug fixes (done) → **Flow C (this spec)** → in-app scheduler → Flow B. Today the
tool only audits each site's homepage plus a manually-curated `extra_paths` list. This spec
extends the crawler to discover and audit additional pages automatically by following
internal links, with a hard page cap, and aggregates scores across every page crawled for
a site.

## Config schema change

`config/sites.yaml`: each site entry gains an optional `max_pages: int` field, defaulting
to 20 when omitted. `extra_paths` is unchanged in meaning — those paths are always included
as crawl seeds (alongside the homepage) even if no discovered link points at them.

```yaml
sites:
  - domain: example.com
    display_name: Example
    extra_paths: ["/pricing"]
    max_pages: 20          # NEW, optional, defaults to 20
    banned_terms: []
```

## Crawler changes (`src/crawler.py`)

`crawl_site(site_cfg: dict) -> dict` becomes a breadth-first crawl instead of a fixed-list
fetch:

1. Seed the queue with the homepage path (`/`) and every path in `extra_paths`.
2. Maintain a `visited: set[str]` of normalized URLs (fragment stripped, e.g.
   `https://example.com/about#team` → `https://example.com/about`) to avoid re-fetching or
   infinite-looping on link cycles.
3. Pop a URL from the queue; if already visited, skip. Otherwise fetch raw + rendered HTML
   exactly as today (`fetch_raw_html`, `fetch_rendered_html`), mark visited, append to the
   `pages` list in the return value (same per-page shape as today: `{"path", "raw",
   "rendered"}` — `path` becomes the full normalized URL rather than a bare path string, so
   downstream code and the dashboard can display/link to the exact crawled page).
4. After fetching a page, extract same-domain `<a href>` targets from its rendered HTML via
   a new internal-only helper `_extract_same_domain_links(html: str, base_url: str) ->
   list[str]` — a lightweight BeautifulSoup pass (href + urljoin + netloc comparison,
   mirroring the classification logic already in `seo_checks.extract_seo_data`, but
   deliberately NOT calling `extract_seo_data` itself here, to avoid computing full SEO data
   twice per page — once during traversal, once during scoring). Skip any URL whose path
   ends in a non-HTML extension (`.pdf`, `.jpg`, `.jpeg`, `.png`, `.gif`, `.svg`, `.css`,
   `.js`, `.zip`, `.mp4`, `.mp3`, `.ico`, `.woff`, `.woff2`) before enqueueing.
5. Enqueue newly-discovered, not-yet-visited links. Stop when `len(visited) >=
   max_pages` or the queue is empty.
6. `robots.txt`/`sitemap.xml` fetches stay exactly as today — once per site, independent of
   page count.

Every per-page fetch keeps its existing try/except isolation (one bad page in the crawl
never aborts the site's run) — this property is unchanged, just now applies to N pages
instead of 1 + len(extra_paths).

## Scoring changes (`run_audit.py` orchestration + `src/report.py`)

`audit_one_site` currently runs `extract_seo_data`/`analyze_js_shell`/`check_banned_terms`
against `crawl_result["pages"][0]` (the homepage) only. It changes to loop over every page
in `crawl_result["pages"]`, skipping any page whose raw/rendered fetch errored (same
crawl-failure isolation logic as today, just per-page instead of whole-site — a single
failed page among N successful ones no longer aborts the site's audit, it's just excluded
from the averages):

- `seo_data` per page → `score_seo`/`score_ui_ux` computed per page, then the SITE's score
  for each category is the arithmetic mean across all successfully-scored pages.
- `analyze_js_shell` per page → the site's `is_js_shell` becomes `any(page["is_js_shell"]
  for page in per_page_results)` (one client-rendered page is a real problem, not something
  an average should dilute away). The average raw/rendered ratio across pages is still
  computed and stored for visibility, but doesn't drive the boolean.
- `check_banned_terms` per page → each match dict gains a `"page"` key (the page's URL) —
  added by the orchestration layer wrapping `check_banned_terms`'s existing per-page output,
  not a change to `check_banned_terms`'s own signature. `score_policy` counts total matches
  across all pages exactly as it counts them today (the deduction formula is unchanged,
  only the input list is now multi-page).
- Internal links from every page are merged into one list and deduped (`dict.fromkeys`,
  same technique as the existing single-page dedup) before `check_broken_links` runs once
  per unique URL — a link repeated across many pages' navs is still checked exactly once.
- `robots_result`/`sitemap_result` (site-level, fetched once) feed `score_ai_readiness`
  exactly as today — unaffected by page count.

`src/report.py`'s scoring functions (`score_seo`, `score_ui_ux`, `score_ai_readiness`,
`score_policy`) keep their existing per-page signatures unchanged — they still score one
page's data at a time. The averaging happens one layer up, in `run_audit.py`, which calls
each scoring function once per page and averages the results. This keeps `report.py`'s
functions simple and testable exactly as they are today; no new averaging logic needs unit
tests inside `report.py` itself, only in the orchestration code that calls them.

## What does NOT change

- `db.py`'s schema and `insert_run`/`get_history` — one row per (domain, run_timestamp)
  still holds one composite score set per category, same as today.
- The web dashboard — per the agreed scope, Site Detail keeps showing aggregated
  site-level scores and issue lists, no per-page breakdown UI in this pass.
- `templates/dashboard.html.j2` — same reasoning, no changes needed.
- Reusing one Chromium instance across pages instead of launching fresh per page — a real
  performance improvement, explicitly out of scope for this spec (tracked as a backlog
  item, not a blocker).
- Recursively resolving `sitemapindex` sub-sitemaps — still out of scope (from the bug-fix
  pass spec), unrelated to this crawl-depth work.

## Safety / politeness

`max_pages` (default 20) is the only new bound — it caps total pages fetched per site per
run regardless of how many links are discovered, keeping run time and load on the target
site predictable. No new rate-limiting is introduced in this pass (each page fetch is
already sequential, matching today's behavior).

## Testing

- `src/crawler.py`: unit tests for `_extract_same_domain_links` (pure function, fixture
  HTML with internal/external/non-HTML-extension links, no network) and for the BFS
  traversal logic in `crawl_site` (mocked `fetch_raw_html`/`fetch_rendered_html`, verifying
  the queue expands correctly, stops at `max_pages`, doesn't re-visit URLs, and correctly
  seeds from `extra_paths`).
- `run_audit.py`: no existing test file covers this CLI orchestration script directly (per
  the original build's own final review, this was flagged as the single highest-value
  missing test — "no test anywhere exercises `run_audit.audit_one_site`"). This spec adds
  one: a test for the new multi-page averaging logic, extracted into a small testable
  helper function (not tested via subprocess/CLI invocation) so the averaging math itself
  gets real coverage for the first time.
- No live network calls, no live subprocess calls, no live Playwright/Chromium launches in
  any test — same as every existing test in this codebase.

## Out of scope

- Web dashboard per-page breakdown (per your answer).
- Chromium-instance reuse across pages.
- Sitemapindex sub-sitemap resolution.
- Rate-limiting / configurable crawl delay between page fetches.
- Scheduling, Flow B — separate sub-projects per the agreed decomposition.
