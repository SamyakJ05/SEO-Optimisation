# Flow B — DataForSEO Competitive Data — Design Spec

Date: 2026-08-09
Status: Approved for implementation

## Purpose

Fourth and final sub-project of "fix everything and implement everything left": bug fixes
(done) → Flow C (done) → in-app scheduler (done) → **Flow B (this spec)**. Adds paid
competitive data — rank tracking, keyword gap analysis, backlinks — via the DataForSEO API,
as originally deferred in the Flow A build brief ("Flow B (DataForSEO paid competitive
data) — separate spec once this codebase is proven").

Credentials are not available yet. The feature must ship fully wired but harmlessly inert
until an account exists, and must have a single, obvious switch to turn it on later with no
code changes.

## Confirmed decisions

- **Global on/off flag**, not per-site. `DATAFORSEO_ENABLED` env var (plus
  `DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD`) gates the entire feature everywhere — backend
  routes, frontend nav/page.
- **All three data types**: rank tracking, keyword gap, backlinks — matches the original
  build brief's Flow B scope.
- **Per-site inputs (`target_keywords`, `competitors`) live in `config/sites.yaml`**, same
  hand-edited file as `extra_paths`/`banned_terms`/`max_pages`. No new UI for managing
  these lists.
- **Manual trigger only, web button, cost-estimate-then-confirm gate.** No CLI flag, no
  scheduler integration — scheduled/automatic paid API spend is explicitly out of scope.
  This matches the original brief's requirement for an explicit cost-confirmation gate
  before any paid API call fires.

## Feature gate

Three environment variables, read once at backend startup (same pattern as
`PAGESPEED_API_KEY` in `src/performance.py`):

- `DATAFORSEO_ENABLED` — `"true"`/`"1"` to enable; anything else (including unset) means
  disabled.
- `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` — DataForSEO account credentials, used for
  HTTP Basic Auth against their v3 API.

The feature is considered enabled only if `DATAFORSEO_ENABLED` is truthy AND both
credential vars are non-empty. This three-way check happens in one place
(`web/backend/flowb_config.py`, a small `is_flow_b_enabled() -> bool` helper) and every
other layer (routes, frontend) defers to it — no duplicated gate logic.

When disabled:
- `GET /api/flow-b/status` still returns `200 {"enabled": false}` (never errors — the
  frontend always needs to ask this).
- Every other `/api/flow-b/*` route returns `403` with a clear message ("DataForSEO
  integration is not configured").
- The frontend hides the "Competitive" nav link and, if the page is reached directly,
  shows a "Flow B is not configured" message instead of any data UI.

No code changes are needed to activate the feature later — only setting the three env vars.

## DataForSEO client (`src/dataforseo.py`)

Thin wrapper over DataForSEO's v3 REST API (`https://api.dataforseo.com/v3/...`), HTTP
Basic Auth via `login:password`. Follows `src/performance.py`'s existing external-API
pattern: bounded retries on 429/5xx with backoff, returns `None` (with a logged warning) on
any failure rather than raising — a Flow B run is best-effort per data type, one failing
call must not crash the whole run.

Three functions, each independently callable and independently mockable in tests:

```python
def fetch_rank_tracking(domain: str, keywords: list[str], login: str, password: str) -> list[dict] | None:
    """One SERP Organic Live Advanced call per keyword. Returns
    [{"keyword": str, "position": int | None}, ...] (position None = not found in
    top results), or None if every call failed."""

def fetch_keyword_gap(domain: str, competitors: list[str], login: str, password: str) -> list[dict] | None:
    """One DataForSEO Labs domain-intersection call per competitor. Returns
    [{"competitor_domain": str, "keyword": str, "competitor_position": int}, ...]
    for keywords the competitor ranks for that `domain` does not, or None on failure."""

def fetch_backlinks_summary(domain: str, login: str, password: str) -> dict | None:
    """One Backlinks Summary Live call. Returns
    {"referring_domains": int, "total_backlinks": int}, or None on failure."""
```

No live network calls, no live credentials, in any test — `requests.get`/`requests.post`
fully mocked, matching every other external-API test in this codebase
(`tests/test_performance.py`'s pattern).

## Config input

`config/sites.yaml` gains two new optional per-site fields, defaulting to `[]` when absent
(existing sites need no edits to keep working):

```yaml
sites:
  - domain: example.com
    display_name: Example
    extra_paths: []
    max_pages: 5
    banned_terms: []
    target_keywords: []   # NEW — keywords to rank-track for this site
    competitors: []       # NEW — competitor domains for keyword-gap analysis
```

## Storage

Three new tables in the existing `audit_history.db`, created via `src/db.py`'s `init_db`
(same file, same connection, same `timeout=10`/WAL pattern as `audit_runs` and
`site_schedules`). Each is an append-only timestamped snapshot, mirroring `audit_runs`'
history-over-time design — no upsert, every run adds new rows:

```sql
CREATE TABLE IF NOT EXISTS keyword_ranks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    position INTEGER,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS keyword_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    competitor_domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    competitor_position INTEGER NOT NULL,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backlink_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    referring_domains INTEGER,
    total_backlinks INTEGER,
    checked_at TEXT NOT NULL
);
```

## Cost estimate

DataForSEO bills per API call; exact current rates are not available in this environment
and depend on account tier, so the estimate uses **placeholder per-call cost constants**,
defined in one place (`src/dataforseo.py`) so they're trivial to correct once real pricing
is known:

```python
RANK_TRACKING_COST_PER_KEYWORD = 0.006   # SERP Organic Live Advanced, approximate
KEYWORD_GAP_COST_PER_COMPETITOR = 0.02   # DataForSEO Labs domain-intersection, approximate
BACKLINKS_SUMMARY_COST = 0.02            # Backlinks Summary Live, approximate
```

`estimate_flow_b_cost(target_keywords: list[str], competitors: list[str]) -> float`:

```
len(target_keywords) * RANK_TRACKING_COST_PER_KEYWORD
+ len(competitors) * KEYWORD_GAP_COST_PER_COMPETITOR
+ BACKLINKS_SUMMARY_COST
```

Displayed to the user before they confirm a run. Labeled "estimated" in the UI, not
guaranteed exact.

## API surface

- `GET /api/flow-b/status` → `{"enabled": bool}`. Always 200, never gated (this is the gate
  check itself).
- `GET /api/flow-b/estimate/{domain}` → `{"estimated_cost_usd": float, "keyword_count": int,
  "competitor_count": int}`, computed from that domain's `target_keywords`/`competitors` in
  `config/sites.yaml`. 403 if disabled, 404 if domain not in config.
- `POST /api/flow-b/run/{domain}` (body: `{"confirm": bool}`) → runs all three fetches
  synchronously in the request handler (no subprocess/SSE — a handful of HTTP calls, not a
  browser crawl, so no need for the audit-run job-tracking machinery), persists each
  successful result to its table, returns the fresh results:
  `{"rank_tracking": [...] | null, "keyword_gap": [...] | null, "backlinks": {...} | null}`.
  403 if disabled, 404 if domain not in config, 400 if `confirm` is not `true`.
- `GET /api/flow-b/history/{domain}` → most recent stored snapshot per table for that
  domain (for the frontend to show "last run" data without re-triggering a paid call). 403
  if disabled.

## Frontend

New page, `/competitive`, added as a 5th sidebar nav link — but the link itself only
renders once `GET /api/flow-b/status` has confirmed `enabled: true` (checked once on app
load, same as any other page-gating decision). Reaching `/competitive` directly while
disabled shows a plain "Flow B is not configured — set DATAFORSEO_ENABLED and credentials"
message, no crash, no partial UI.

When enabled, the page lists configured sites; each has a "Run Competitive Data" button.
Clicking it first calls `/api/flow-b/estimate/{domain}` and shows the estimated cost in a
confirm dialog; only on explicit confirm does it call `/api/flow-b/run/{domain}` with
`confirm: true`. Results render as three sections: rank table (keyword → position),
keyword-gap table (competitor → keyword → their position), backlinks summary (two numbers).
Previously stored results load from `/api/flow-b/history/{domain}` on page load, so the
page isn't empty before the first paid run.

## Testing

- `src/dataforseo.py`'s three fetch functions — full mock coverage of success, partial
  failure (some keywords fail, others succeed), total failure (all calls fail → `None`),
  and retry/backoff behavior, mirroring `tests/test_performance.py`'s existing patterns.
  No real HTTP, no real credentials.
- `estimate_flow_b_cost` — pure function, straightforward unit tests across keyword/
  competitor count combinations including zero of each.
- `flowb_config.is_flow_b_enabled()` — unit tests for all four truthy/falsy combinations of
  the three env vars (monkeypatched, never real credentials).
- API routes — `TestClient` tests for both the disabled-gate (403s) and enabled path (mocked
  `src/dataforseo.py` functions, no real network), same style as `tests/test_main_api.py`.
- No live DataForSEO account, no live network calls, anywhere in the test suite — this
  cannot be exercised end-to-end until real credentials exist, which is expected and fine;
  the feature-gate design means a fully-tested-but-disabled feature is the correct shipped
  state.

## Out of scope

- Scheduler integration — Flow B never runs automatically, by design (cost control).
- CLI entrypoint/flag — web button only.
- Multi-provider abstraction (only DataForSEO, no swappable backend).
- Keyword discovery/suggestion beyond gap analysis (no "find new keyword ideas" feature).
- Historical trend charts for rank/backlink data beyond the latest-snapshot view (`Trends`
  page already covers score history; Flow B's own trend charting can be a later addition
  once the data exists to chart).
- Exact DataForSEO pricing — the cost-estimate constants are approximate placeholders,
  correctable in one place once real account pricing is confirmed.
