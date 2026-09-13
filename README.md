<p align="center">
  <img src="web/frontend/public/brand/signalscan-logo.png" width="112" alt="SignalScan logo" />
</p>

<h1 align="center">SignalScan</h1>

<p align="center">Private, self-hosted SEO intelligence for the sites you own.</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" />
  <img alt="React" src="https://img.shields.io/badge/React-18-149ECA?logo=react&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white" />
  <img alt="Docker ready" src="https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white" />
  <img alt="License MIT" src="https://img.shields.io/badge/License-MIT-green" />
</p>

> GitHub repo slug is still `SEO-Optimisation`. Product name is **SignalScan**. See [ARCHITECTURE.md](ARCHITECTURE.md).

SignalScan crawls your sites and turns technical signals into an evidence-backed action plan. It includes a polished landing page, a responsive audit workspace, and a self-contained static report—without sending your site data to a hosted SaaS.

## What it checks

- SEO fundamentals: titles, descriptions, canonicals, headings, links, and crawl coverage.
- Performance: PageSpeed Insights / Core Web Vitals when an optional API key is configured.
- AI readiness: rendered content and robots access for common AI crawlers.
- Structured data: JSON-LD completeness for common schema.org types.
- UX and policy: page-level UX heuristics and configurable banned terms.
- Health trends, schedules, ad-hoc scoring, and optional paid competitive data through DataForSEO.

## Quick start

### Docker (recommended)

```bash
cp .env.example .env
mkdir -p reports
touch credentials.json token.json
docker compose up --build
```

Open `http://localhost:8000`. The public landing page is at `/`; the working dashboard is at `/app`.

The compose file deliberately binds to `127.0.0.1`. If you expose this app through a reverse proxy, add authentication there first—the API has no built-in user accounts.

### Local development

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium

cd web/frontend && npm ci && npm run build && cd ../..
uvicorn web.backend.main:app --reload
```

For frontend hot reload, run `cd web/frontend && npm run dev` in a second terminal. Vite proxies API calls to the local backend.

## Configure sites

Edit `config/sites.yaml`:

```yaml
sites:
  - domain: example.com
    display_name: Example
    extra_paths: ["/pricing"]
    max_pages: 20
    banned_terms: []
```

`max_pages` controls crawl scope and target-site load. The crawler follows same-domain links breadth-first, starting at the homepage and `extra_paths`.

## Optional integrations

Copy `.env.example` to `.env` and set only what you need:

| Setting | Purpose |
| --- | --- |
| `PAGESPEED_API_KEY` | Adds PageSpeed Insights performance data. |
| `DATAFORSEO_*` | Enables paid competitive insights; runs require an in-app confirmation. |
| `credentials.json` | Enables Search Console data after a one-time OAuth flow. |

Search Console tokens and credentials are ignored by Git. Complete its OAuth flow locally before using Docker, as the callback opens in your browser.

## Run a command-line audit

```bash
python run_audit.py --sites config/sites.yaml --out reports/
python run_audit.py --sites config/sites.yaml --doctor
```

The first command writes `reports/dashboard.html` and appends history to SQLite. The doctor command checks Python packages, Playwright, and configured integrations before an audit.

## Production notes

- Keep the included localhost-only Docker port binding unless you have an authenticated reverse proxy.
- Container platforms can use `GET /health` for a lightweight liveness check.
- Persist `audit_history.db`, `reports/`, and `config/sites.yaml`; the compose file already mounts them.
- Back up the SQLite database before image or host upgrades.
- Use OS scheduling, not the in-app scheduler, when audits must run while the service is offline.
- Pin and regularly update the base images and Python/Node dependencies as part of your normal release process.

## Verify changes

```bash
pytest
cd web/frontend && npm run build
```

## License

MIT. See [LICENSE](LICENSE).
