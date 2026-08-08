# seo-audit-tool — Design Spec (Flow A: free build)

Date: 2026-08-08
Status: Approved for implementation

## Purpose

Repeatable, self-hosted SEO/site-health audit tool for 9 owned domains, replacing manual
audits with a scriptable pipeline that produces real numbers (not estimates) and stores
history for trend tracking. Runs entirely on free tools/APIs. A future Flow B (separate
pass, not in this spec) adds paid competitive-intelligence data behind a `--paid` flag.

## Sites

Configured in `config/sites.yaml`, one entry per domain, `extra_paths` and `banned_terms`
empty by default:

- intellifunnellabs.com
- intellifunnel.io
- reachgrid-networks.com
- reboundq.com
- summitvertex.com
- retainiq.cloud
- techshorts.io
- piccolomind.com
- samyak.space

## Architecture

Layered pipeline, one direction of data flow, each module independently testable:

```
crawler.py ──> seo_checks.py ──┐
           └─> ai_readiness.py ├──> report.py ──> db.py (SQLite)
performance.py ─────────────────┤              └─> dashboard.html (Jinja2)
search_console.py ──────────────┤
policy_checks.py ────────────────┘
```

- `crawler.py`: per site, fetches raw HTML (`requests`, desktop UA, 15s timeout, no JS) and
  rendered HTML (Playwright headless Chromium, network-idle wait, `document.body.innerText`
  + full rendered HTML). Also fetches `/robots.txt` and `/sitemap.xml` as raw text. Every
  site wrapped in try/except — DNS failure, timeout, or non-200 logs a warning and the run
  continues to the next site.
- `seo_checks.py`: parses RENDERED HTML — title, meta description, canonical, H1–H6
  hierarchy, `og:*`/`twitter:*` tags, JSON-LD blocks (flag parse errors), internal/external
  link counts, images missing `alt`, viewport meta presence, word count. Checks every
  internal link's HTTP status (HEAD, fallback GET), reports 4xx/5xx as broken. Each link
  check wrapped in its own try/except so one bad link doesn't abort the page's checks.
- `ai_readiness.py`: raw-fetch text length vs. rendered text length — flags "JS shell" if
  raw is under ~10% of rendered or under a 200-char floor. Parses robots.txt per AI-crawler
  UA (GPTBot, ClaudeBot, PerplexityBot, Google-Extended, CCBot, OAI-SearchBot): allowed /
  disallowed / unmentioned. Validates sitemap.xml is well-formed, counts URLs.
- `performance.py`: PageSpeed Insights API v5, mobile + desktop, reads `PAGESPEED_API_KEY`
  from env. **If the env var is unset, skip PSI calls for all sites, log one warning, mark
  the Performance category `N/A` for scoring (excluded from composite, not scored as 0).**
  When configured: 2s delay between calls, exponential backoff up to 3 retries on 429/5xx.
- `search_console.py`: OAuth2 via local `credentials.json` (gitignored), cached refresh
  token in `token.json` (gitignored). Pulls last 90 days Search Analytics (clicks,
  impressions, CTR, avg position, top 20 queries) + Sitemaps API status per verified
  property. **If `credentials.json` is missing, or a domain isn't verified/found, skip that
  domain/category with a clear warning, mark `N/A`, never fail the run.**
- `policy_checks.py`: per site, scans rendered text for each configured `banned_terms`
  string, reports exact matches with surrounding context.
- `db.py`: SQLite (`audit_history.db`), one row per (domain, run_timestamp): full result as
  JSON + scalar columns (`performance_score` nullable for N/A, `seo_score`,
  `ai_readiness_score`, `broken_link_count`). `CREATE TABLE IF NOT EXISTS` — migration-safe.
- `report.py`: aggregates one run into per-site JSON, computes 0–100 composite score per
  category (Performance / SEO / AI-Readiness / UI-UX-structural / Policy) — categories
  marked N/A excluded from the composite, not treated as 0. Renders self-contained HTML
  dashboard (inline CSS/JS, no external requests) from `templates/dashboard.html.j2`:
  scorecard grid (color-coded red/amber/green, N/A badge where unconfigured), flagged-issues
  list by severity, per-site per-category trend line (last 12 runs, pure SVG) from SQLite
  history.
- `run_audit.py`: CLI — `python run_audit.py --sites config/sites.yaml [--out reports/]`.
  Runs pipeline for every configured site sequentially, writes DB, regenerates dashboard,
  prints plain-text pass/fail summary to stdout.

## Error handling

Every per-site and per-check operation is isolated: a failure in one site's crawl, one
broken link check, or one missing credential never aborts the overall run. Failures are
logged with enough context to act on (domain, check name, error) and the run continues.

## Testing

pytest suite, `tests/fixtures/` holds 3 saved HTML pages (clean, JS-shell, broken JSON-LD
schema). `test_seo_checks.py` and `test_ai_readiness.py` exercise parsing logic against
fixtures with zero live network calls — `requests`/Playwright calls mocked wherever a test
needs them.

## This build's live smoke test

Live run limited to `intellifunnellabs.com` only (crawler → seo_checks → ai_readiness →
policy_checks). PSI and GSC are skipped (no credentials configured yet this session) and
render as N/A in the dashboard. The other 8 sites exist in `sites.yaml` but are not crawled
in this smoke test — full 9-site run happens once credentials are wired up separately.

## Out of scope (this spec)

- Flow B (DataForSEO paid competitive data) — separate spec once this codebase is proven.
- Multi-page crawl depth beyond `extra_paths` config (noted in brief as a possible Flow C).
- Scheduling (cron/Task Scheduler) — the brief notes this as a follow-up, not part of the
  build itself.
