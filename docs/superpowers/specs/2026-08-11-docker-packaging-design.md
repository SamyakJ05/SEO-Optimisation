# Docker Packaging — Design Spec

Date: 2026-08-11
Status: Approved for implementation

## Purpose

Fourth of five sub-projects requested in one ask, inspired by comparing against OpenSEO and
Claude SEO: schema.org checking (done, merged) → composite health score (done, merged) →
pre-flight doctor check (done, merged) → **Docker packaging (this spec)** → keyword
discovery. Packages the tool so it can be run as a container instead of requiring a manual
Python/Node/Playwright setup on the host.

## Confirmed decisions

- **Single container**, not a multi-container split. The existing app already unifies
  everything one process needs: `web/backend/main.py` (FastAPI) serves the API, serves the
  built frontend as static files, AND triggers scheduled/ad-hoc audits by subprocessing
  `run_audit.py` in the same Python environment (`web/backend/runs.py:32` runs
  `[sys.executable, "run_audit.py", ...]`). Splitting into separate web/worker containers
  would add network/IPC complexity for no isolation benefit, since the CLI and the web
  server already share one venv today.
- **Multi-stage build**: a `node:20-slim` stage builds the frontend (`npm ci && npm run
  build`), producing `web/frontend/dist/`; a `mcr.microsoft.com/playwright/python:v1.47.0`
  stage (version-matched to `requirements.txt`'s pinned `playwright==1.47.0`) is the runtime
  — Chromium and its OS-level dependencies are pre-baked into this image, so no `playwright
  install` step is needed at build time (this directly avoids the exact failure mode
  `--doctor`'s Chromium check exists to catch on a manual setup).
- **`docker-compose.yml` included**, not just a bare Dockerfile. The tool has several things
  worth persisting/configuring outside the image (DB, sites config, reports, optional GSC
  credentials, several API keys) — one `docker compose up` wires all of that instead of
  requiring users to hand-assemble `docker run` flags.
- **Ad-hoc CLI runs happen via `docker compose exec`** against the same running container
  — no separate CLI-only image or service.

## Container contents & runtime

- `EXPOSE 8000`, `CMD ["uvicorn", "web.backend.main:app", "--host", "0.0.0.0", "--port", "8000"]`
  — matches the existing README's `uvicorn web.backend.main:app` invocation, just bound to
  all interfaces instead of localhost-only, and without `--reload` (dev-only flag).
- `WORKDIR /app` inside the image, holding the full repo (application source copied to
  `/app`). `main.py`'s `REPO_ROOT` resolution and `runs.py`'s subprocess both assume
  cwd-relative paths like `run_audit.py`, `config/sites.yaml`, `reports/` — `/app` matching
  `WORKDIR` is what makes those existing relative paths resolve correctly with no code
  changes.
- Image bakes in the actual application source and a copy of `config/sites.yaml` as a
  fallback so the image is runnable standalone (e.g. in CI) without requiring a mount; real
  deployments override it via the compose volume mount described below.

## Persistence & configuration (docker-compose.yml)

Volumes (bind mounts, so a user's real data lives on the host, not trapped in the
container):
- `./audit_history.db:/app/audit_history.db` — survives container recreation.
- `./config/sites.yaml:/app/config/sites.yaml` — the user's real site list.
- `./reports:/app/reports` — generated HTML dashboards, browsable from the host.
- `./credentials.json:/app/credentials.json` (optional — only relevant if Search Console is
  configured; compose mounts it unconditionally but the app already treats a missing file
  as "GSC unconfigured", matching `--doctor`'s existing optional-check semantics).

Environment variables passed through via compose's `environment:` block (all of these
already exist as env vars the app reads today — no new env-var plumbing needed):
`PAGESPEED_API_KEY`, `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`, `DATAFORSEO_ENABLED`.
`AUDIT_DB_PATH` and `SITES_CONFIG_PATH` are left at their defaults (`main.py`'s existing
fallbacks resolve to the mounted paths above automatically since compose mounts onto the
same paths the defaults already point at).

## `.dockerignore`

Excludes: `.git`, `.worktrees/`, `venv/`, `node_modules/`, `__pycache__/`, `*.pyc`, `docs/`,
`*.db`, `reports/`, `web/frontend/dist/` (rebuilt fresh in the build stage, never copied
from host). Keeps the build context small and guarantees a stale local DB or `node_modules`
never gets baked into the image.

## Testing

No unit tests apply to a Dockerfile/compose file — there's no function to assert against.
Verification is a live build-and-run smoke test, executed manually as the plan's final task
(not part of the automated `pytest` suite, matching how `--doctor`'s Task 4 was verified
live rather than mocked):
1. `docker build` succeeds.
2. `docker compose up` starts cleanly; the frontend loads at `http://localhost:8000/`; an
   API route (e.g. `/api/sites`) responds.
3. `docker compose exec web python run_audit.py --doctor` — inside the container, every
   required check should PASS (Python version, packages, and — the whole point of this
   sub-project — Chromium, since it's pre-baked, not manually installed).
4. `docker compose exec web python run_audit.py --adhoc-url https://example.com` — one real
   ad-hoc audit against the existing safe smoke-test target, confirming Playwright/Chromium
   actually renders a page inside the container, not just that the binary resolves.

## Out of scope

- Kubernetes manifests or any orchestration beyond docker-compose.
- A separate reverse-proxy/nginx layer in front of uvicorn — direct `uvicorn --host 0.0.0.0`
  is sufficient for this tool's scale; a reverse proxy is an infra decision for whoever
  deploys it, not this tool's concern.
- Multi-arch image builds or publishing to a container registry (Docker Hub, GHCR, etc.) —
  this sub-project produces a Dockerfile/compose setup a user builds locally, not a
  published, versioned image.
- A CI pipeline that auto-builds/pushes the image on every commit.
- Changing `run_audit.py`, `main.py`, or `runs.py` to be container-aware — they already read
  every path/credential from env vars with sensible defaults; the container just supplies
  values for those existing hooks, no application code changes needed.
