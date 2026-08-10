# Ad-hoc Website Scoring — Design Spec

Date: 2026-08-10
Status: Approved for implementation

## Purpose

Second of two sub-projects requested in one ask ("improve the UI... and add functionality
to score any website"): UI overhaul (done, merged) → **ad-hoc website scoring (this spec)**.
Lets a user paste any URL — not just a domain hand-configured in `config/sites.yaml` — and
get the same full SEO/AI-readiness/UI-UX/policy audit report the rest of the tool produces,
without needing to add it to the tracked config first.

## Confirmed decisions

- **New dedicated page**, `/score` ("Score a Site"), own sidebar nav link. Not folded into
  Overview.
- **Full multi-page BFS crawl**, same `src/crawler.py` logic every configured site already
  uses — not a single-page-only quick check.
- **Results saved**, in a small "recently scored" history list on the `/score` page itself —
  not ephemeral, but also not merged into the existing `audit_runs` history that drives
  Overview/Trends/SiteDetail for configured sites.

## Storage

New table, `adhoc_runs`, in the same `audit_history.db` (created via `src/db.py`'s
`init_db`, same pattern as every prior table added to this file):

```sql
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
```

Deliberately separate from `audit_runs`: an ad-hoc score for a domain that happens to also
be in `sites.yaml` must never mix into that site's real trend history, and ad-hoc runs must
never appear on Overview, Trends, or trigger a dashboard re-render.

## `run_audit.py` change

New optional `--adhoc-url` argument. When present:

- `config/sites.yaml` is not read for site selection at all (the CLI still requires
  `--sites` for backward-compat argument-parsing simplicity, but its contents are ignored
  in this mode).
- A synthetic one-off site config is built from the URL: `{"domain": <parsed hostname>,
  "display_name": <parsed hostname>, "extra_paths": [], "banned_terms": [], "max_pages": 5}`.
- That config runs through the existing `audit_one_site` function — the exact same crawl,
  scoring, and report-building pipeline every configured site uses. No parallel code path
  for scoring logic.
- The result is inserted into `adhoc_runs`, not `audit_runs`.
- `render_dashboard` is skipped entirely (same guard pattern the `--domain` flag already
  uses for single-site runs) — an ad-hoc run never touches `reports/dashboard.html`.

## Security: URL validation (SSRF protection)

This feature fetches a server-side HTTP request to a URL the user typed — real SSRF
surface (a malicious or careless input could target `169.254.169.254` cloud metadata,
`localhost`, or another internal service reachable from the host running this tool). This
is treated as a mandatory baseline requirement, not an optional hardening step.

New module, `src/url_validation.py`:

```python
def validate_public_url(raw_url: str) -> str:
    """Returns a normalized URL safe to fetch, or raises ValueError with a
    user-facing message. Rejects non-http(s) schemes and any hostname that
    resolves to a private, loopback, link-local, reserved, or multicast IP."""
```

- Only `http`/`https` schemes accepted.
- Hostname resolved via DNS; every resolved IP checked against Python's `ipaddress`
  private/loopback/link-local/reserved/multicast predicates — any match rejects the URL.
- Literal `localhost` rejected outright (some resolvers don't route it through normal DNS
  checks).
- Applied in **two** places for defense in depth: the API route (rejects before any
  subprocess is even spawned) and inside `run_audit.py`'s `--adhoc-url` handling (so direct
  CLI usage is covered too, not just the web path).
- **Accepted residual risk, explicitly not engineered around here**: DNS-rebinding (a
  hostname resolving to a public IP at validation time, then a private IP at actual fetch
  time) is not defended against. This tool is a self-hosted, single-owner instance — the
  threat model does not currently justify the complexity of re-validating at every redirect
  hop or pinning resolved IPs through to the actual `requests`/Playwright fetch calls. Noted
  here so it's a documented decision, not an oversight.

## API surface

- `POST /api/adhoc/run` — body `{"url": string}`. Validates via `validate_public_url`
  (400 with the validation message on failure). On success, calls the existing
  `runs.start_run(sites_path=SITES_CONFIG_PATH, out_dir="reports", cwd=REPO_ROOT,
  adhoc_url=validated_url)` — reusing the exact job-tracking/locking machinery the "Run
  Audit" button and Flow B's scheduler already use, including the single-run-at-a-time
  constraint. Returns `{"run_id": ...}`, or 409 if a run is already in progress (same
  `RuntimeError` → 409 pattern as `/api/runs`). The frontend streams progress via the
  **already-existing** `GET /api/runs/{run_id}/stream` route — no new streaming endpoint
  needed, since that route is already generic over any `run_id` `start_run` produces.
- `GET /api/adhoc/history` — returns the most recent 20 rows from `adhoc_runs`, newest
  first, each with its full parsed `result_json` inline (no separate per-row detail
  endpoint — the history list is small enough that this avoids an extra round trip per
  click).

`web/backend/runs.py`'s `start_run` gains an optional `adhoc_url: str | None = None`
parameter, passed through as `--adhoc-url <url>` in the subprocess argv when set (mutually
exclusive with the existing `domain` parameter — the route layer only ever sets one).

## Frontend

New page, `/score` ("Score a Site" in the sidebar, added as a 6th/7th nav link alongside
the existing ones — not gated behind any feature flag, unlike Flow B's Competitive tab,
since this has no external paid dependency).

- URL input + "Score" button (Tailwind-styled, matching the design system from the UI
  overhaul branch). Disabled while a run is in progress, mirroring `RunAuditButton`'s
  state machine and reusing the existing `streamRun` SSE client function unchanged.
- On stream completion, calls `GET /api/adhoc/history`, takes the newest entry, and
  displays its full report using a **shared component extracted from `SiteDetail.tsx`**:
  `ReportSections` (new, `web/frontend/src/components/ReportSections.tsx`), taking a
  `report: any` prop and rendering the same SEO / Broken Links / AI Crawler Readiness /
  Policy / Core Web Vitals / Search Console `Card` sections `SiteDetail.tsx` already has.
  `SiteDetail.tsx` is refactored to use this shared component too, so both pages render
  identically and stay in sync automatically — no duplicated JSX.
- Below the current result, a simple table of the rest of the history (domain/URL,
  timestamp, scores via the existing `Badge` component) — clicking a row swaps which
  report is displayed (all client-side, since the full list is already loaded).

## Testing

- `src/url_validation.py` — unit tests covering: valid public URL passes; non-http(s)
  scheme rejected; `localhost` rejected; a hostname resolving to a private/loopback/
  link-local/reserved IP rejected (mocked `socket.getaddrinfo`, no real DNS lookups in
  tests); unresolvable hostname rejected with a clear message.
- `run_audit.py`'s `--adhoc-url` path — mocked `audit_one_site`/`crawl_site`, confirms the
  synthetic site config is built correctly, `insert_adhoc_run` (not `insert_run`) is
  called, and `render_dashboard` is skipped.
- `src/db.py` — table-creation test for `adhoc_runs`, matching the existing pattern for
  every other table.
- API routes — `TestClient` tests for `POST /api/adhoc/run` (valid URL starts a run, 400 on
  invalid URL via a mocked/forced validation failure, 409 when busy) and
  `GET /api/adhoc/history` (empty state, populated state, ordering).
- No live network calls, no live DNS resolution, no live subprocess/Playwright calls in any
  test — matches every other sub-project's testing approach in this codebase.

## Out of scope

- Scheduling ad-hoc runs (manual only, same reasoning as Flow B).
- Editing or deleting history entries (view-only; the 20-row cap keeps it naturally bounded
  — old rows simply age out of the `LIMIT 20` query, never explicitly deleted, so the table
  grows unbounded in storage even though only the most recent 20 are ever shown; acceptable
  for a self-hosted single-owner tool's SQLite file).
- Rate limiting beyond the existing single-run-at-a-time lock.
- DNS-rebinding protection (see Security section above — explicitly accepted, not deferred
  by oversight).
- Any change to how configured sites (`sites.yaml`) are audited — this is purely additive.
