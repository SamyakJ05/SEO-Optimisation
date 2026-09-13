# SignalScan architecture

Product name is **SignalScan**. GitHub slug is still `SEO-Optimisation`.

## What it is

Self-hosted SEO and AI-readiness auditor. You point it at sites you own. It crawls them, scores technical signals, and writes an evidence-backed action plan. Site data stays on the host. There is no multi-tenant SaaS path in this repo.

## Runtime shape

```
sites.yaml ──► crawler (Playwright + HTTP)
                    │
                    ▼
              checkers ── SEO / CWV / AI robots / JSON-LD / UX / banned terms
                    │
                    ▼
              SQLite history + HTML report + FastAPI workspace
                    │
                    ▼
              React dashboard at /app   (landing page at /)
```

- **API:** FastAPI (`web/backend`), `GET /health` for liveness.
- **UI:** React 18 + Vite (`web/frontend`). Dev server proxies to the API.
- **CLI:** `run_audit.py` writes `reports/dashboard.html` and appends SQLite history.
- **Config:** `config/sites.yaml` (domain, extra paths, max pages, banned terms).
- **Optional egress:** PageSpeed Insights, DataForSEO, Google Search Console OAuth. All off unless keys exist.

## Trust boundary

Docker Compose binds `127.0.0.1` on purpose. The API has no user accounts. If you put this on a public URL, put auth on the reverse proxy first.

Persist `audit_history.db`, `reports/`, and `config/sites.yaml`. Use OS cron when the process is not running; do not rely on the in-app scheduler for that case.

## Rename

Rename the GitHub repo to `signalscan` when convenient. GitHub keeps redirects.
