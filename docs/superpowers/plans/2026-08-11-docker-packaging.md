# Docker Packaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Package the SEO audit tool (FastAPI backend + React frontend + Playwright-based
CLI) as a single Docker container, runnable via `docker compose up`, with no code changes
to the application itself.

**Architecture:** A multi-stage `Dockerfile` — a `node:20-slim` stage builds the React
frontend to static files, then a `mcr.microsoft.com/playwright/python:v1.47.0` stage (which
already has Chromium and its OS dependencies pre-installed) becomes the runtime, running
`uvicorn web.backend.main:app`. A `docker-compose.yml` wires host volumes for the SQLite DB,
sites config, and generated reports, plus environment variables for the optional API
integrations. Ad-hoc CLI runs happen via `docker compose exec` against the same container —
no separate CLI image.

**Tech Stack:** Docker, docker-compose, `mcr.microsoft.com/playwright/python:v1.47.0`,
`node:20-slim`.

## Global Constraints

- Single container — no multi-service split. The app already unifies API + static frontend
  + CLI subprocess-triggering in one Python process; splitting adds complexity with no
  isolation benefit.
- Runtime base image version MUST match `requirements.txt`'s pinned `playwright==1.47.0`
  exactly (`mcr.microsoft.com/playwright/python:v1.47.0`) — a version mismatch between the
  Python `playwright` package and the pre-installed browser binaries breaks automation.
- `WORKDIR /app` inside the image — `main.py`'s `REPO_ROOT` resolution and `runs.py`'s
  `[sys.executable, "run_audit.py", ...]` subprocess both rely on cwd-relative paths
  (`run_audit.py`, `config/sites.yaml`, `reports/`) that only resolve correctly if the
  container's cwd is the repo root.
- `EXPOSE 8000`, `CMD` runs `uvicorn web.backend.main:app --host 0.0.0.0 --port 8000` (no
  `--reload` — that's dev-only and matches production usage).
- No code changes to `run_audit.py`, `web/backend/main.py`, or `web/backend/runs.py` — every
  path/credential they need is already read from an env var with a sensible default; the
  container only needs to supply values for those existing hooks.
- No unit tests apply to a Dockerfile/compose file (nothing to assert against in Python).
  Verification is a live build-and-run smoke test (Task 4), not `pytest`.

---

### Task 1: Dockerfile and .dockerignore

**Files:**
- Create: `Dockerfile`
- Create: `.dockerignore`

**Interfaces:**
- Produces: a buildable image tagged locally (e.g. `docker build -t seo-audit-tool .`),
  consumed by Task 2's `docker-compose.yml` and Task 4's live verification.

- [ ] **Step 1: Write `.dockerignore`**

```
.git
.worktrees/
venv/
node_modules/
__pycache__/
*.pyc
.pytest_cache/
docs/
*.db
*.db-wal
*.db-shm
reports/
web/frontend/dist/
web/frontend/node_modules/
web/frontend/tsconfig.tsbuildinfo
credentials.json
token.json
.env
```

- [ ] **Step 2: Write `Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1

# ---- Frontend build stage ----
FROM node:20-slim AS frontend-build
WORKDIR /frontend
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci
COPY web/frontend/ ./
RUN npm run build

# ---- Runtime stage ----
FROM mcr.microsoft.com/playwright/python:v1.47.0

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY run_audit.py ./
COPY src/ ./src/
COPY templates/ ./templates/
COPY config/ ./config/
COPY web/__init__.py ./web/__init__.py
COPY web/backend/ ./web/backend/
COPY --from=frontend-build /frontend/dist/ ./web/frontend/dist/

EXPOSE 8000
CMD ["uvicorn", "web.backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: Build the image and verify it succeeds**

Run: `docker build -t seo-audit-tool .`
Expected: build completes with no errors, ending in something like `Successfully tagged
seo-audit-tool:latest` (exact success message varies by Docker version, but the command
must exit 0).

- [ ] **Step 4: Sanity-check the image starts and serves the frontend**

Run:
```bash
docker run --rm -d -p 8000:8000 --name seo-audit-smoke seo-audit-tool
sleep 3
curl -sf http://localhost:8000/ | grep -qi "<!doctype html" && echo "frontend OK"
curl -sf http://localhost:8000/api/sites && echo "" && echo "api OK"
docker stop seo-audit-smoke
```
Expected: both `curl` calls succeed (exit 0), "frontend OK" and "api OK" both print. This
container has no volumes mounted yet (Task 2 adds those) — `/api/sites` should still respond
with an empty or default list rather than crash, since `main.py`'s `lifespan` already calls
`init_db` unconditionally to keep read-only endpoints working before any audit has run.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile .dockerignore
git commit -m "Add Dockerfile and .dockerignore for containerized deployment"
```

---

### Task 2: docker-compose.yml

**Files:**
- Create: `docker-compose.yml`

**Interfaces:**
- Consumes: the image built by Task 1's `Dockerfile` (referenced via `build: .`).
- Produces: a `web` service other tooling (Task 3's docs, Task 4's smoke test) refers to by
  name for `docker compose exec web ...` commands.

- [ ] **Step 1: Write `docker-compose.yml`**

```yaml
services:
  web:
    build: .
    ports:
      - "8000:8000"
    volumes:
      - ./audit_history.db:/app/audit_history.db
      - ./config/sites.yaml:/app/config/sites.yaml
      - ./reports:/app/reports
      - ./credentials.json:/app/credentials.json:ro
    environment:
      - PAGESPEED_API_KEY=${PAGESPEED_API_KEY:-}
      - DATAFORSEO_ENABLED=${DATAFORSEO_ENABLED:-}
      - DATAFORSEO_LOGIN=${DATAFORSEO_LOGIN:-}
      - DATAFORSEO_PASSWORD=${DATAFORSEO_PASSWORD:-}
    restart: unless-stopped
```

Note: the `./audit_history.db` and `./credentials.json` bind mounts require those files to
exist on the host before `docker compose up` (Docker creates a directory instead of failing
if the source path is missing, which would break a plain-file mount) — Task 3's README
section documents creating an empty `audit_history.db` (`touch audit_history.db`) and notes
`credentials.json` is optional.

- [ ] **Step 2: Verify compose config is valid**

Run: `docker compose config`
Expected: prints the fully-resolved compose configuration with no errors (exit 0). This
validates YAML syntax and variable interpolation without starting anything.

- [ ] **Step 3: Bring the stack up and verify it serves correctly**

```bash
touch audit_history.db
docker compose up -d --build
sleep 3
curl -sf http://localhost:8000/api/sites && echo "" && echo "compose API OK"
docker compose down
```
Expected: both commands succeed, "compose API OK" prints.

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml
git commit -m "Add docker-compose.yml for local self-hosted deployment"
```

---

### Task 3: README documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a "## Running with Docker" section**

Add after the existing "## Pre-flight environment check" section:

```markdown
## Running with Docker

The whole app (API, web dashboard, and the audit CLI) runs in a single container — no
local Python/Node/Playwright setup needed.

```bash
touch audit_history.db credentials.json   # first run only, so the bind mounts have files to attach to
docker compose up -d --build
```

The dashboard is now at `http://localhost:8000/`. `config/sites.yaml`, `audit_history.db`,
and `reports/` are bind-mounted from the host, so edits to your site list and generated
reports persist across container restarts.

Optional integrations (PageSpeed, Search Console, DataForSEO) are configured the same way
as a non-Docker install: set `PAGESPEED_API_KEY` / `DATAFORSEO_*` in a `.env` file next to
`docker-compose.yml` (compose reads it automatically), or overwrite the placeholder
`credentials.json` created above with your real Search Console credentials file. Don't skip
the `touch credentials.json` step above even if you don't plan to use Search Console —
Docker/Podman silently creates a directory at that path instead of a file if it's missing
when the container starts, which then blocks placing a real credentials file there later.

Run the pre-flight doctor check or a one-off ad-hoc audit inside the running container:

```bash
docker compose exec web python run_audit.py --sites config/sites.yaml --doctor
docker compose exec web python run_audit.py --sites config/sites.yaml --adhoc-url https://example.com
```
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "Document running the tool with Docker"
```

---

### Task 4: Live build-and-run smoke test

No source changes expected — this is an end-to-end verification of the full container
setup, run for real (matching the doctor-check sub-project's Task 4 pattern of a live,
unmocked final check rather than an automated test).

- [ ] **Step 1: Full clean build**

```bash
docker compose down -v 2>/dev/null
docker compose build --no-cache
```
Expected: succeeds with no errors. `--no-cache` catches any layer that only worked because
of stale local Docker cache.

- [ ] **Step 2: Start the stack and confirm the dashboard loads**

```bash
touch audit_history.db
docker compose up -d
sleep 3
curl -sf http://localhost:8000/ | grep -qi "<!doctype html" && echo "dashboard OK"
```
Expected: "dashboard OK" prints.

- [ ] **Step 3: Run `--doctor` inside the container and confirm Chromium passes without any
  manual install step**

```bash
docker compose exec web python run_audit.py --sites config/sites.yaml --doctor
```
Expected: `[PASS] Playwright Chromium browser: ...` — the whole point of using the official
Playwright base image is that this passes with zero extra setup, unlike a bare Python image
where it would `[FAIL]` until someone remembers to run `playwright install chromium`. Confirm
the other required checks (Python version, packages, sites config, write access) also PASS,
and exit code is 0 (`echo $?` after the command, or re-run with `; echo "exit: $?"`).

- [ ] **Step 4: Run a real ad-hoc audit inside the container**

```bash
docker compose exec web python run_audit.py --sites config/sites.yaml --adhoc-url https://example.com
```
Expected: completes without error, prints a summary line including an Overall score. This
confirms Playwright/Chromium actually renders a page inside the container (not just that the
binary resolves, which `--doctor` alone checks) — the browser has to launch, navigate, and
extract rendered HTML for the audit to produce a result at all.

- [ ] **Step 5: Confirm a report file lands in the host-mounted `reports/` directory**

```bash
ls -la reports/
```
Expected: contains recently-modified files (the ad-hoc run doesn't render the dashboard, but
any earlier `--sites`-based run would place `index.html` here — for this task, confirming
the directory is writable and shared between host and container via the mount is what
matters. If `reports/` is empty because only the ad-hoc audit above has run, that is
expected and not a failure — the ad-hoc endpoint intentionally never touches the dashboard).

- [ ] **Step 6: Tear down**

```bash
docker compose down
```

- [ ] **Step 7: If everything passed, there's nothing further to commit**

This task is verification-only unless a step found something to fix, in which case commit
that fix with a clear message.
