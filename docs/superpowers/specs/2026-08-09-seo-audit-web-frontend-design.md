# seo-audit-tool Web Frontend — Design Spec

Date: 2026-08-09
Status: Approved for implementation

## Purpose

Add a Semrush-style local web app on top of the existing `seo-audit-tool` (built
2026-08-08, currently a CLI that generates one static `dashboard.html` per run). The web
app reads the same `audit_history.db` SQLite file, presents it across four pages with a
persistent sidebar nav, and can trigger new audit runs itself with a live-streamed log
instead of requiring a separate CLI invocation.

## Non-goals

- No competitor/backlink/keyword-volume data — that's Flow B (DataForSEO), not built.
  Every page shows exactly the data the existing pipeline (crawler, seo_checks,
  ai_readiness, performance, search_console, policy_checks) already produces.
- No multi-user auth — single-user local tool, same trust model as the CLI today.
- No job queue / Redis / Celery — one run at a time, in-memory job tracking, resets on
  backend restart.
- No changes to `src/*.py`, `run_audit.py`, `db.py`'s schema, or the existing static
  `templates/dashboard.html.j2` — this is purely additive. The CLI keeps working exactly
  as it does today, unchanged.

## Architecture

```
web/
  backend/
    __init__.py
    main.py            # FastAPI app, mounts routers, serves built frontend static files
    db_queries.py       # read-only queries against audit_history.db (new file, reuses schema from src/db.py)
    sites_config.py     # loads config/sites.yaml for domain -> display_name/banned_terms
    runs.py              # POST /api/runs job spawn + in-memory job tracking + SSE stream
  frontend/
    package.json
    vite.config.ts
    src/
      main.tsx
      App.tsx            # router + sidebar layout
      api.ts              # typed fetch wrappers for the API surface below
      pages/
        Overview.tsx
        SiteDetail.tsx
        SiteAudit.tsx
        Trends.tsx
      components/
        ScoreBadge.tsx
        TrendChart.tsx     # recharts wrapper
        RunAuditButton.tsx  # trigger + SSE log panel
```

Backend: FastAPI, run via `uvicorn web.backend.main:app`. Dev mode runs `vite dev`
separately on a different port with a proxy to the API; production/normal use runs
`npm run build` once and FastAPI serves the built `web/frontend/dist/` directory directly,
so `python -m web.backend.main` (or a documented uvicorn command) is the only thing you
run day to day.

Frontend: React 18 + Vite + TypeScript, `react-router-dom` for the 4 routes, `recharts`
for trend charts, plain `fetch`/`EventSource` — no additional state-management library
needed at this scope (React Query is a reasonable upgrade later, not required for v1).

## Data access

`web/backend/db_queries.py` opens `audit_history.db` read-only (`sqlite3.connect(path,
uri=True)` with a `mode=ro` URI, or a plain connection since this is a local single-user
tool — plain connection is fine, no need for URI mode complexity) and provides:

- `list_sites_with_latest_scores(db_path, sites_config) -> list[dict]` — LEFT JOINs the
  configured site list (from `sites_config.py`, so unaudited sites still appear) against
  each domain's most-recent `audit_runs` row (via `MAX(run_timestamp)` per domain).
- `get_site_detail(db_path, domain) -> dict | None` — latest row's full `result_json`
  parsed, plus the site's run history (reuses the same query shape as `src/db.py`'s
  `get_history`, uncapped or capped at a generous limit like 50 for the trends chart).
- `list_all_issues(db_path, sites_config) -> list[dict]` — for each site's latest run,
  parses `result_json` and flattens `broken_links`, `policy_matches`, and a JS-shell flag
  (from `ai_result.js_shell.is_js_shell`) into one list of
  `{domain, type, severity, detail}` rows for the Site Audit page.

`result_json` already contains everything needed (`seo_data`, `broken_links`, `ai_result`,
`policy_matches`, `perf_result`, `gsc_result`) per the fix applied in the final review of
the original build — no changes to what gets written there.

## API surface

- `GET /api/sites` → `list_sites_with_latest_scores` result.
- `GET /api/sites/{domain}` → `get_site_detail` result; 404 if domain isn't in
  `config/sites.yaml`.
- `GET /api/issues` → `list_all_issues` result.
- `POST /api/runs` → starts a new audit run via `subprocess.Popen(["python",
  "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports/"], cwd=<repo root>)`.
  Inherits the parent process's environment (so `PAGESPEED_API_KEY`/`credentials.json`
  work exactly as they do for the CLI, no special-casing needed). Returns `{run_id}`.
  Returns `409 Conflict` if a run is already in progress — only one at a time, both
  because concurrent writers to the same SQLite file are a real risk and because this is
  a single-user tool where a second concurrent run is never intended.
- `GET /api/runs/{run_id}/stream` → Server-Sent Events, one event per line of the
  subprocess's stdout/stderr (merged), plus a final `event: done` with the exit code.
  Implemented with FastAPI's `StreamingResponse` and `media_type="text/event-stream"` —
  no extra dependency needed beyond what's already in `requirements.txt`.
- Job state lives in an in-memory dict in `runs.py` (`{run_id: {status, process, log_lines,
  started_at}}`), not persisted. A backend restart mid-run does NOT kill the `run_audit.py`
  subprocess (it's a separate process) — it keeps running and its SQLite writes complete
  normally, but the backend loses track of it, so a subsequent `POST /api/runs` won't see
  it as "busy" and could start a second concurrent run. Documented as a known v1
  limitation (not a data-safety issue, since SQLite handles the writes correctly either
  way) rather than solved with process-tracking persistence.

## Frontend pages

- **Overview** (`/`): scorecard grid, one card per configured site (from `GET
  /api/sites`) — 5 category scores color-coded red/amber/green/grey-N/A exactly like the
  existing dashboard template's logic, sortable by any column, click-through to Site
  Detail. Includes the `RunAuditButton` in the page header.
- **Site Detail** (`/sites/:domain`): score trend line chart (recharts, one line per
  category, x-axis = run timestamp) fed by the site's history; full breakdown sections for
  SEO data (title/meta/canonical/headings/broken links), AI-readiness (JS-shell status,
  per-crawler robots.txt table, sitemap validity), policy matches, PSI Core Web Vitals (or
  an "not configured" empty state), GSC clicks/impressions/top-queries (or empty state).
- **Site Audit** (`/audit`): cross-site table from `GET /api/issues`, sortable/filterable
  by domain, issue type, severity — mirrors Semrush's Site Audit issue log.
- **Trends** (`/trends`): multi-site overlay line charts — one chart per category, all
  configured sites plotted together, for spotting regressions across the whole portfolio
  at a glance.
- Persistent sidebar: logo/title, nav links to the 4 pages, and the run-trigger status
  indicator (idle / running / last run result) visible from anywhere.

## Error handling

- Backend: every DB query function returns empty/None gracefully for sites with no runs
  yet (matches the CLI's own "skip gracefully" philosophy) rather than raising — the
  Overview page must render all 9 configured sites even before the first run.
- Frontend: each page shows a loading state, an explicit empty state ("no runs yet — click
  Run Audit"), and a fetch-error state distinct from "no data" — never a blank page or an
  uncaught exception surfaced to the user.
- SSE stream: if the subprocess exits non-zero, the final `event: done` payload includes
  the exit code and the frontend shows a clear failure banner rather than a silent stop.

## Testing

- Backend: `pytest` tests for `db_queries.py` against a small temp SQLite file seeded with
  known rows (no live subprocess in these tests) — mirrors the existing project's
  no-live-network-calls testing philosophy from `tests/test_seo_checks.py` /
  `tests/test_ai_readiness.py`.
- `runs.py`'s subprocess/SSE logic is tested with the subprocess call mocked (assert the
  right command is constructed, the 409-when-busy behavior, and that stdout lines get
  forwarded) — no real `run_audit.py` execution in automated tests, that's proven
  separately by the existing CLI's own smoke test.
- Frontend: component-level tests are out of scope for v1 given this is a solo internal
  tool; a manual click-through smoke test (covered in the implementation plan's final task)
  substitutes, same pattern as the original build's live smoke test.

## Out of scope (this spec)

- Auth/multi-user.
- Persisted job history across backend restarts.
- Editing `config/sites.yaml`/`config/keywords.yaml` from the UI.
- Any Flow B (paid API) data or panels.
- Mobile-responsive polish beyond basic usability — this is a desktop tool used at a desk,
  like Semrush itself.
