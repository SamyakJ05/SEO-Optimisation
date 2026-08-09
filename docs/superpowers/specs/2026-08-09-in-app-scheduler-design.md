# In-app Scheduler — Design Spec

Date: 2026-08-09
Status: Approved for implementation

## Purpose

Third of four sub-projects requested in one ask ("fix everything and implement everything
left"): bug fixes (done) → Flow C (done) → **in-app scheduler (this spec)** → Flow B. Lets
each site have its own recurring audit schedule (daily or weekly, at a chosen time),
executed automatically by the running web backend — no external cron/Task Scheduler setup
needed, at the cost of only firing while `uvicorn` is actually running (explicitly accepted
by the human partner; documented limitation, not a bug).

## Confirmed decisions

- **Per-site schedules**, not one global schedule.
- **Fires only while the web server process is running.** Missed runs (server down at the
  scheduled time) are simply skipped, not caught up.
- **Simple schedule model**: daily or weekly at a chosen `HH:MM`, server-local time. No
  cron-expression support, no new dependency (no `croniter` or similar).
- **Single-run-at-a-time constraint preserved.** If a site becomes due while another run
  (scheduled or manually triggered) is in progress, it's simply retried on the next check
  tick — no queueing infrastructure, no data loss, just a short delay.

## Storage

New SQLite table in the same `audit_history.db`, created via `src/db.py`'s `init_db`
(alongside the existing `audit_runs` table):

```sql
CREATE TABLE IF NOT EXISTS site_schedules (
    domain TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    frequency TEXT NOT NULL DEFAULT 'daily',   -- 'daily' | 'weekly'
    time_of_day TEXT NOT NULL DEFAULT '02:00', -- "HH:MM", 24h, server-local time
    day_of_week INTEGER,                        -- 0=Monday..6=Sunday, only used if frequency='weekly'
    last_scheduled_run_at TEXT                   -- ISO timestamp, NULL until first scheduled run fires
);
```

One row per domain (created lazily on first `PUT`, or pre-seeded for every configured site
— implementation detail for the plan). Not part of `config/sites.yaml`: schedules are a
runtime setting toggled through the UI, not hand-edited crawl config, so they belong in the
database the web app already reads/writes, not a YAML file meant for git-tracked config.

## Due-check logic

A pure, directly-testable function — no real clock, no I/O — decides whether a schedule is
due right now:

```python
def is_schedule_due(schedule: dict, now: datetime) -> bool:
    """schedule: {"enabled", "frequency", "time_of_day", "day_of_week", "last_scheduled_run_at"}
    last_scheduled_run_at is a datetime or None."""
```

- Disabled schedules are never due.
- **Daily**: due once `now` has passed today's `HH:MM`, and `last_scheduled_run_at` (if any)
  is not on the same calendar date as `now` — so it fires once per day, at or after the
  target time, even if the exact minute is missed by tick timing.
- **Weekly**: due once `now`'s weekday matches `day_of_week` AND `now` has passed today's
  `HH:MM`, and `last_scheduled_run_at` (if any) is more than 6 days before `now` — so it
  fires once per week.

## Execution loop

A background `asyncio` task, started from `web/backend/main.py`'s existing `lifespan`
context manager (alongside the current `init_db(DB_PATH)` call) via `asyncio.create_task`,
runs for the lifetime of the server process:

1. Every 60 seconds, load all `site_schedules` rows.
2. For each `is_schedule_due(...)` row, attempt `runs.start_run(sites_path=..., out_dir="reports",
   cwd=REPO_ROOT, domain=row["domain"])` — reusing the exact same job-tracking/SSE
   machinery the "Run Audit" button already uses, just scoped to one domain.
3. If `start_run` raises `RuntimeError` (another run already in progress), log and move on
   — that site stays due and gets retried on the next tick.
4. On successful start, immediately update that row's `last_scheduled_run_at` to the
   current time (set when the run STARTS, not when it completes, so a long-running audit
   doesn't get re-triggered on a later tick while still in flight).

## `run_audit.py` change

Add an optional `--domain` CLI argument. When provided, filter the loaded `config["sites"]`
list down to the single matching entry before the per-site loop (log a clear error and
exit non-zero if no site in the config matches). This is a small, reusable addition — also
useful for manual single-site debugging runs outside of scheduling — not a restructuring of
the CLI's existing contract (omitting `--domain` keeps today's "run every configured site"
behavior identical).

`web/backend/runs.py`'s `start_run` gains an optional `domain: str | None = None` parameter,
passed through as `--domain <domain>` in the `subprocess.Popen` argv when set.

## API surface

- `GET /api/schedules` → list of `{domain, display_name, enabled, frequency, time_of_day,
  day_of_week, last_scheduled_run_at}` for every site in `config/sites.yaml`, joined against
  `site_schedules` (defaulting to `enabled: false` for a site with no row yet — mirrors the
  existing "unaudited sites still appear gracefully" pattern from `list_sites_with_latest_scores`).
- `PUT /api/schedules/{domain}` → upserts that domain's schedule row from a JSON body
  (`enabled`, `frequency`, `time_of_day`, `day_of_week`). Validates `frequency` is one of
  `daily`/`weekly`, `time_of_day` matches `HH:MM`, `day_of_week` is `0-6` when `frequency`
  is `weekly` (and ignored/nullable otherwise) — 400 on invalid input, matching the existing
  FastAPI validation style.

## Frontend

New page, `/schedule`, added to the sidebar nav (4th link, alongside Overview/Site
Audit/Trends). A table, one row per configured site: domain/display name, an enabled
toggle, a frequency dropdown (daily/weekly), a time input, a day-of-week dropdown (shown
only when frequency is weekly), a "last scheduled run" column, and a Save action per row
(or auto-save on change — implementation detail for the plan). No changes to the existing
Overview/SiteDetail/SiteAudit/Trends pages or the `RunAuditButton` component — manual
triggering stays exactly as it is today, scheduling is fully additive.

## Testing

- `is_schedule_due` — pure function, extensive test coverage (daily due/not-due at various
  times, weekly due/not-due by day and time, already-ran-today/this-week guards, disabled
  schedules never due) with no real clock (inject `now` directly).
- The execution loop itself (`asyncio` task body) is exercised via a smaller, focused test
  of its one-tick logic (given a set of schedule rows and a fixed `now`, does it call
  `start_run` for the right domains and update `last_scheduled_run_at` correctly) — mocked
  `start_run`, no real subprocess, no real sleep loop.
- `run_audit.py`'s `--domain` filtering — a small addition to the existing
  `tests/test_run_audit.py`.
- No live network calls, no live subprocess calls, no live Playwright/Chromium launches, no
  real `asyncio.sleep(60)` waits in any test.

## Out of scope

- Timezone handling (server-local only).
- Catch-up runs for missed schedules (server was down at the scheduled time).
- More than daily/weekly frequency options.
- Editing `extra_paths`/`max_pages`/`banned_terms` from the new `/schedule` page (that's
  still hand-edited `config/sites.yaml` — this page only adds scheduling).
- Flow B — the next and final sub-project.
