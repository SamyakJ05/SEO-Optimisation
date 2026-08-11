# seo-audit-tool

Free, self-hosted SEO / site-health / AI-crawler-readiness audit tool for your own sites.

## Setup

1. Python 3.11+ required.
2. Create and activate a virtualenv:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

### Free PageSpeed Insights API key (optional but recommended)

1. Go to Google Cloud Console → create/select a project.
2. APIs & Services → Library → enable "PageSpeed Insights API". No billing account required.
3. APIs & Services → Credentials → Create Credentials → API key.
4. `export PAGESPEED_API_KEY=your-key-here`

Without this, Performance scores show as N/A in the dashboard — everything else still runs.

### Free Search Console API access (optional but recommended)

1. Verify each domain as a property in Google Search Console (Settings → Ownership
   verification → DNS TXT record or HTML file).
2. In the same Google Cloud project, enable the "Google Search Console API".
3. Credentials → Create Credentials → OAuth client ID → Desktop app. Download the JSON,
   save as `credentials.json` in this directory (gitignored).
4. First run will open a browser to authorize; the resulting token is cached in
   `token.json` (gitignored) so you won't re-authenticate every run.

Without `credentials.json`, GSC data shows as N/A — everything else still runs.

## Running

```bash
python run_audit.py --sites config/sites.yaml --out reports/
```

Prints a pass/fail summary table to stdout, writes `reports/dashboard.html`
(self-contained, open directly in a browser), and appends history to
`audit_history.db` (SQLite) for trend charts on future runs.

## Site configuration

Each entry in `config/sites.yaml` (and `config/sites.smoke.yaml`) supports:

| Field | Required | Default | Notes |
|---|---|---|---|
| `domain` | Yes | — | e.g. `example.com`, no scheme |
| `display_name` | Yes | — | Shown in the dashboard |
| `extra_paths` | No | `[]` | Paths always crawled as seeds, even if not linked from the homepage (e.g. `["/pricing"]`) |
| `max_pages` | No | `20` | Caps how many pages are crawled per site per run. The crawler follows same-domain links breadth-first from the homepage (plus `extra_paths` as additional seeds) until it reaches this many pages or runs out of links to follow. |
| `banned_terms` | No | `[]` | Strings that must never appear in the site's rendered text — flagged as policy violations |

Raising `max_pages` crawls more of a site per run at the cost of a longer run (each page
requires a real Playwright render) and more load on the target site.

With `max_pages > 1`, SEO and UI/UX scores are averaged across every page successfully
crawled for a site (not just the homepage). AI-readiness treats the site as a JS shell if
ANY crawled page is one (not an average — one client-rendered page is a real problem
regardless of how many other pages are fine). A banned term counts once per site for
scoring purposes even if it appears on multiple crawled pages (every occurrence is still
listed for review, just not double-penalized).

## Tests

```bash
pytest
```

## Web dashboard (optional)

A local Semrush-style web app is available on top of the same `audit_history.db` — a
richer, always-current alternative to the static `reports/dashboard.html`.

### One-time setup

```bash
source venv/bin/activate
pip install -r requirements.txt   # fastapi/uvicorn are included
cd web/frontend
npm install
npm run build
cd ../..
```

Note: run `uvicorn` from the repo root (see "Running" below) so the "Run Audit" button's
subprocess launches with the expected working directory.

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

## Competitive data (Flow B, optional)

Paid competitive data via [DataForSEO](https://dataforseo.com/): rank tracking, keyword
gap analysis, keyword discovery, and backlinks. Disabled by default — the app runs identically without it
until you configure an account.

**To enable**, set three environment variables before starting the backend:

```bash
export DATAFORSEO_ENABLED=true
export DATAFORSEO_LOGIN=your-dataforseo-login
export DATAFORSEO_PASSWORD=your-dataforseo-password
```

Then, per site in `config/sites.yaml`, optionally add the keywords to track and
discover, and competitors to compare against:

```yaml
sites:
  - domain: example.com
    display_name: Example
    extra_paths: []
    max_pages: 5
    banned_terms: []
    target_keywords: ["widget shop", "buy widgets online"]
    competitors: ["competitor-a.com", "competitor-b.com"]
```

A "Competitive" tab appears in the sidebar once the three environment variables are set.
Each run is manually triggered from that page and shows an estimated cost before you
confirm — this integration never runs automatically (no scheduler support, by design,
since it costs money per call). Cost estimates are approximate; DataForSEO's actual
per-call pricing depends on your account tier. When `target_keywords` is populated,
keyword discovery is included automatically, adding a flat per-run cost on top of
per-keyword tracking and per-competitor gap analysis fees.

## Ad-hoc website scoring

The web dashboard's "Score a Site" page runs the same full audit as your configured
sites — multi-page crawl, SEO/AI-readiness/UI-UX/policy scoring, PageSpeed and Search
Console checks where configured — against any URL you type in, without adding it to
`config/sites.yaml` first. Results are saved separately from your configured sites'
history (a small "recently scored" list on the page itself) and never appear on
Overview, Trends, or the static `dashboard.html` — they're a one-off lookup tool, not
tracked over time.

Only `http`/`https` URLs are accepted, and the target's resolved IP is checked against
private/loopback/link-local/reserved ranges before any request is made (basic SSRF
protection, since this feature fetches whatever URL you give it). Like the "Run Audit"
button, only one audit — scheduled, manual, or ad-hoc — can run at a time.

## Structured data (schema.org) checking

Every audit now scores a 6th dimension, **Schema** (0-100), alongside Performance/SEO/AI
Readiness/UI-UX/Policy. It validates any JSON-LD (`<script type="application/ld+json">`)
found on each crawled page against a curated set of common schema.org types —
`Organization`, `WebSite`, `WebPage`, `BreadcrumbList`, `Article`/`BlogPosting`/
`NewsArticle`, `Product`, `FAQPage`, and `LocalBusiness` (plus a few common subtypes) —
checking for each type's core required and recommended properties. This checks
structured-data *completeness*, not Google's specific rich-result eligibility rules (which
are Google's call and change independently of this tool).

A site with no JSON-LD at all scores 60 (a nudge to add it, not a failure — structured data
is optional but recommended). The per-site report's "Structured Data" section lists every
detected type and what's missing from it; sites missing a *required* property for a
recognized type also show up as an issue on the Site Audit page.

## Overall health score

Every audit also computes a single **Overall** score (0-100) summarizing the 6 per-category
scores above, shown prominently on both the Overview page and each site's report:

| Category | Weight |
|---|---|
| SEO | 25% |
| Performance | 20% |
| Policy | 15% |
| AI Readiness | 15% |
| UI/UX | 15% |
| Schema | 10% |

If Performance is unavailable (no `PAGESPEED_API_KEY` configured), the weighted average is
computed over the remaining 5 categories with their weights renormalized to sum to 100% — a
site is never penalized for a score this tool wasn't configured to compute.

**This is not a Google ranking signal or a prediction of search performance.** It's a
prioritization aid to help you see, at a glance, which of your sites need attention most —
the individual findings on each category matter more than the single number. Overview sorts
by Overall by default.

## Pre-flight environment check

Before your first run (or when troubleshooting), verify your environment is set up
correctly:

```bash
python run_audit.py --sites config/sites.yaml --doctor
```

Checks Python version, required packages, whether Playwright's Chromium browser is
actually installed (the most common setup gap — `pip install` succeeds, but the separate
`playwright install chromium` browser download is easy to forget), your sites config's
validity, and write access to the working directory. Also reports (as warnings, never
failures) whether the optional integrations — PageSpeed API, Search Console, DataForSEO,
the web dashboard build — are configured. Exits non-zero only if a required check fails;
optional integrations being unconfigured is expected and won't block a run.

## Running with Docker

The whole app (API, web dashboard, and the audit CLI) runs in a single container — no
local Python/Node/Playwright setup needed.

```bash
touch audit_history.db credentials.json token.json   # first run only, so the bind mounts have files to attach to
docker compose up -d --build
```

The dashboard is now at `http://localhost:8000/`. `config/sites.yaml`, `audit_history.db`,
and `reports/` are bind-mounted from the host, so edits to your site list and generated
reports persist across container restarts.

By default the dashboard is only reachable from this machine (`127.0.0.1:8000`), matching
the non-Docker path's localhost-only default. To make it reachable from other devices on
your network, change the port mapping in `docker-compose.yml` to `"8000:8000"` — but note
the API has no authentication, so only do this on a trusted network, or put a reverse proxy
with auth in front of it.

Optional integrations (PageSpeed, Search Console, DataForSEO) are configured the same way
as a non-Docker install: set `PAGESPEED_API_KEY` / `DATAFORSEO_*` in a `.env` file next to
`docker-compose.yml` (compose reads it automatically), or overwrite the placeholder
`credentials.json` created above with your real Search Console credentials file. Don't skip
the `touch credentials.json` step above even if you don't plan to use Search Console —
Docker/Podman silently creates a directory at that path instead of a file if it's missing
when the container starts, which then blocks placing a real credentials file there later.

Note: an empty placeholder `credentials.json` will make `--doctor` report Search Console
as "configured" even though it isn't — that check only verifies the file exists, not that
it's valid. Ignore that PASS until you've added your real credentials file (see below).

Search Console's OAuth flow needs a real browser the first time, so it can't complete
inside the container. To use it: run the tool normally on your host machine once (outside
Docker, following the "Running" section above) with your real `credentials.json` in place,
complete the browser OAuth prompt, and it'll produce a `token.json` file. Copy both
`credentials.json` and `token.json` into the repo root before starting the container —
subsequent token refreshes happen automatically without another browser prompt.

Run the pre-flight doctor check or a one-off ad-hoc audit inside the running container:

```bash
docker compose exec web python run_audit.py --sites config/sites.yaml --doctor
docker compose exec web python run_audit.py --sites config/sites.yaml --adhoc-url https://example.com
```
