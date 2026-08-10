# Pre-flight Doctor Check — Design Spec

Date: 2026-08-11
Status: Approved for implementation

## Purpose

Third of five sub-projects requested in one ask, inspired by comparing against OpenSEO and
Claude SEO: schema.org checking (done, merged) → composite health score (done, merged) →
**pre-flight doctor check (this spec)** → Docker packaging → keyword discovery. Adds a
`--doctor` flag to `run_audit.py` that verifies the environment is correctly set up before
an audit runs, following Claude SEO's `/seo doctor` pattern — but tailored to this tool's
actual dependencies, not a copy of Claude SEO's own (different) check list.

Today, a missing dependency or an unconfigured environment surfaces as a raw exception mid-
run (or, worse, a silently-degraded result for optional integrations that a user didn't
realize weren't configured). `--doctor` gives an upfront, actionable report instead.

## Confirmed decisions

- **A flag on the existing `run_audit.py` entrypoint**, `--doctor` — not a separate script.
  Matches this codebase's existing convention (`--domain`, `--adhoc-url` are flags on the
  same CLI, not separate commands).
- **New module, `src/doctor.py`**, following the one-module-per-concern pattern
  (`ai_readiness.py`, `seo_checks.py`, `schema_checks.py`, etc.). Pure-ish `run_checks(...)
  -> list[dict]` — each check returns a status without side effects beyond the read-only
  probes described below (no writes, no network calls beyond resolving a browser executable
  path locally).
- **Two severities**: REQUIRED checks (any failure exits non-zero, audits shouldn't be
  attempted) and OPTIONAL checks (warnings only — these mirror integrations this tool
  already treats as "gracefully degrade to N/A when unconfigured," so the doctor check must
  not treat them as failures either).
- **Reuses existing detection logic where it exists** — the Flow B check calls
  `web.backend.flowb_config.is_flow_b_enabled()` directly rather than reimplementing the
  three-env-var check.

## Checks

**Required** (any FAIL → exit code 1, report printed, no audit attempted):
1. Python version ≥ 3.11 (matches the README's stated requirement).
2. Core packages importable: `requests`, `bs4` (beautifulsoup4), `lxml`, `yaml` (PyYAML),
   `jinja2`, `playwright`.
3. Playwright's Chromium browser is actually installed — checked by resolving
   `playwright.sync_api.sync_playwright()`'s `chromium.executable_path` and confirming that
   path exists on disk, WITHOUT launching a browser (fast, no side effects). This is
   specifically called out because "pip install succeeded but the separate `playwright
   install chromium` browser download was never run" is the single most common real-world
   setup failure for Playwright-based tools.
4. `--sites` config file exists, parses as valid YAML, has a `sites` key that is a
   non-empty list, and every entry has a `domain` key. (Today a malformed `sites.yaml`
   fails with a raw `KeyError`/`AttributeError` partway through `main()` — this check moves
   that failure earlier and makes it actionable.)
5. Write access to the current working directory (where `audit_history.db` lives) and to
   the `--out` directory (created via `os.makedirs` if missing, but its parent must be
   writable).

**Optional** (WARN only, never blocks, exit code unaffected):
6. `PAGESPEED_API_KEY` environment variable set (Performance scores; N/A without it today).
7. `credentials.json` present in the working directory (Search Console; N/A without it
   today).
8. Flow B configured, via `flowb_config.is_flow_b_enabled()` (Competitive tab; disabled
   without it today — feature-gated, not a failure).
9. `web/frontend/dist/index.html` present (web dashboard availability — irrelevant for
   CLI-only usage, so purely informational).

## CLI output

```
SEO Audit Tool — Environment Check
===================================
[PASS] Python version (3.12.1, >= 3.11 required)
[PASS] Required packages (requests, bs4, lxml, yaml, jinja2, playwright)
[FAIL] Playwright Chromium browser not installed — run: playwright install chromium
[PASS] config/sites.yaml (9 sites configured)
[PASS] Write access (current directory, reports/)
[WARN] PAGESPEED_API_KEY not set — Performance scores will show as N/A
[WARN] credentials.json not found — Search Console data will show as N/A
[WARN] DataForSEO (Flow B) not configured — Competitive data disabled
[WARN] web/frontend/dist not built — web dashboard unavailable until `npm run build`

4 warnings, 1 failure. Fix failures above before running an audit.
```

Exit code `0` if zero FAILs (regardless of warning count), `1` if any FAIL.

## Testing

- `src/doctor.py`'s individual check functions — unit tests with mocked
  `importlib.util.find_spec`, mocked filesystem paths (`tmp_path` fixtures), and a mocked
  `flowb_config.is_flow_b_enabled()` — no real Playwright browser resolution, no real
  network, no dependency on this machine's actual installed state.
- `run_audit.py`'s `--doctor` flag — a small integration test confirming it calls
  `src.doctor.run_checks` and exits with the correct code based on mocked check results
  (all-pass → 0, one FAIL → 1, only WARNs → 0), without running an actual audit.
- No live network calls, no live Playwright/subprocess calls — matches every prior
  sub-project's testing approach.

## Out of scope

- Auto-fixing any failed check (e.g. auto-running `playwright install chromium`) — report
  and point at the fix command, don't execute it unprompted.
- A `--doctor` mode for the web backend (`uvicorn`) — this is a CLI-only pre-flight check;
  the web app's own startup (`lifespan`) already degrades gracefully for its optional
  integrations, matching the existing pattern.
- Network reachability checks against actual configured site domains — too fragile/slow to
  be a meaningful "doctor" signal; a site being temporarily unreachable is an audit-time
  concern, not an environment-setup concern.
