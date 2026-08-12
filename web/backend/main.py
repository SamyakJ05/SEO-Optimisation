"""FastAPI app: JSON API + SSE run-trigger + static frontend serving."""
import asyncio
import contextlib
import datetime
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src import dataforseo
from src.db import init_db
from src.url_validation import validate_public_url
from web.backend import db_queries, flowb_config, flowb_queries, runs, schedule_queries, sites_config
from web.backend.scheduler_loop import scheduler_loop

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.environ.get("AUDIT_DB_PATH", os.path.join(REPO_ROOT, "audit_history.db"))
SITES_CONFIG_PATH = os.environ.get("SITES_CONFIG_PATH", os.path.join(REPO_ROOT, "config", "sites.yaml"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The web API can be started before any audit run has ever created
    # audit_history.db (run_audit.py normally calls init_db as its first
    # step). Read-only endpoints must still degrade gracefully to an
    # empty-state response instead of crashing with "no such table", so
    # make sure the schema exists as soon as the app boots.
    init_db(DB_PATH)
    scheduler_task = asyncio.create_task(scheduler_loop(DB_PATH, SITES_CONFIG_PATH, REPO_ROOT))
    yield
    scheduler_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await scheduler_task


app = FastAPI(title="seo-audit-tool", lifespan=lifespan)


@app.get("/health", include_in_schema=False)
def health_check():
    """Lightweight liveness endpoint for container platforms and reverse proxies."""
    return {"status": "ok"}


@app.get("/api/sites")
def api_list_sites():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return db_queries.list_sites_with_latest_scores(DB_PATH, sites)


@app.get("/api/sites/{domain}")
def api_site_detail(domain: str):
    detail = db_queries.get_site_detail(DB_PATH, domain)
    if detail is None:
        raise HTTPException(status_code=404, detail="No audit data for this domain")
    return detail


@app.get("/api/issues")
def api_list_issues():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return db_queries.list_all_issues(DB_PATH, sites)


@app.post("/api/runs")
def api_start_run():
    try:
        run_id = runs.start_run(sites_path=SITES_CONFIG_PATH, out_dir="reports", cwd=REPO_ROOT)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/stream")
def api_stream_run(run_id: str):
    if runs.get_job(run_id) is None:
        raise HTTPException(status_code=404, detail="Unknown run_id")

    def event_generator():
        for event in runs.stream_lines_from(run_id):
            yield f"event: {event['event']}\ndata: {event['data']}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


class AdhocRunRequest(BaseModel):
    url: str


@app.post("/api/adhoc/run")
def api_adhoc_run(body: AdhocRunRequest):
    try:
        validated_url = validate_public_url(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        run_id = runs.start_run(sites_path=SITES_CONFIG_PATH, out_dir="reports", cwd=REPO_ROOT, adhoc_url=validated_url)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"run_id": run_id}


@app.get("/api/adhoc/history")
def api_adhoc_history():
    return db_queries.list_adhoc_history(DB_PATH)


class ScheduleUpdate(BaseModel):
    enabled: bool
    frequency: str
    time_of_day: str
    day_of_week: int | None = None


@app.get("/api/schedules")
def api_list_schedules():
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return schedule_queries.list_schedules(DB_PATH, sites)


@app.put("/api/schedules/{domain}")
def api_update_schedule(domain: str, body: ScheduleUpdate):
    if body.frequency not in ("daily", "weekly"):
        raise HTTPException(status_code=400, detail="frequency must be 'daily' or 'weekly'")
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", body.time_of_day):
        raise HTTPException(status_code=400, detail="time_of_day must be HH:MM (24h)")
    if body.frequency == "weekly" and (body.day_of_week is None or not (0 <= body.day_of_week <= 6)):
        raise HTTPException(status_code=400, detail="day_of_week (0-6) is required when frequency is 'weekly'")
    schedule_queries.upsert_schedule(DB_PATH, domain, body.enabled, body.frequency, body.time_of_day, body.day_of_week)
    return {"status": "ok"}


def _find_configured_site(domain: str) -> dict | None:
    sites = sites_config.load_sites_config(SITES_CONFIG_PATH)
    return next((s for s in sites if s["domain"] == domain), None)


class FlowBRunRequest(BaseModel):
    confirm: bool


@app.get("/api/flow-b/status")
def api_flow_b_status():
    return {"enabled": flowb_config.is_flow_b_enabled()}


@app.get("/api/flow-b/estimate/{domain}")
def api_flow_b_estimate(domain: str):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    site = _find_configured_site(domain)
    if site is None:
        raise HTTPException(status_code=404, detail="Unknown domain")
    target_keywords = site.get("target_keywords") or []
    competitors = site.get("competitors") or []
    return {
        "estimated_cost_usd": dataforseo.estimate_flow_b_cost(target_keywords, competitors),
        "keyword_count": len(target_keywords),
        "competitor_count": len(competitors),
    }


@app.post("/api/flow-b/run/{domain}")
def api_flow_b_run(domain: str, body: FlowBRunRequest):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    site = _find_configured_site(domain)
    if site is None:
        raise HTTPException(status_code=404, detail="Unknown domain")
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm must be true to run a paid Flow B check")

    login, password = flowb_config.get_credentials()
    checked_at = datetime.datetime.now().isoformat(timespec="seconds")

    rank_tracking = dataforseo.fetch_rank_tracking(domain, site.get("target_keywords") or [], login, password)
    if rank_tracking:
        flowb_queries.persist_rank_tracking(DB_PATH, domain, rank_tracking, checked_at)

    keyword_gap = dataforseo.fetch_keyword_gap(domain, site.get("competitors") or [], login, password)
    if keyword_gap:
        flowb_queries.persist_keyword_gap(DB_PATH, domain, keyword_gap, checked_at)

    keyword_ideas = dataforseo.fetch_keyword_ideas(site.get("target_keywords") or [], login, password)
    if keyword_ideas:
        flowb_queries.persist_keyword_ideas(DB_PATH, domain, keyword_ideas, checked_at)

    backlinks = dataforseo.fetch_backlinks_summary(domain, login, password)
    if backlinks:
        flowb_queries.persist_backlinks_summary(DB_PATH, domain, backlinks, checked_at)

    return {"rank_tracking": rank_tracking, "keyword_gap": keyword_gap, "keyword_ideas": keyword_ideas, "backlinks": backlinks}


@app.get("/api/flow-b/history/{domain}")
def api_flow_b_history(domain: str):
    if not flowb_config.is_flow_b_enabled():
        raise HTTPException(status_code=403, detail="DataForSEO integration is not configured")
    return flowb_queries.get_latest_snapshot(DB_PATH, domain)


_frontend_dist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
if os.path.isdir(_frontend_dist):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(_frontend_dist, "assets")),
        name="frontend-assets",
    )
    # Vite copies files from frontend/public into dist unchanged. Mount this
    # separately so branding files resolve as real images instead of falling
    # through to the SPA catch-all route.
    _brand_dir = os.path.join(_frontend_dist, "brand")
    if os.path.isdir(_brand_dir):
        app.mount("/brand", StaticFiles(directory=_brand_dir), name="brand-assets")


# Catch-all MUST be the last route registered: FastAPI matches routes in
# registration order, so every /api/* route above still takes precedence.
# Registered unconditionally (not gated on os.path.isdir(_frontend_dist)) so
# its /api/* exclusion guard is always live and always testable, regardless
# of whether the frontend has been built. Any other path (known SPA route or
# not) gets index.html with a 200 so react-router-dom's BrowserRouter can
# take over client-side — this is what makes deep links and browser refresh
# work on non-"/" routes. If the frontend hasn't been built, index.html
# won't exist and we 404 cleanly instead of crashing.
@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not Found")
    index_path = os.path.join(_frontend_dist, "index.html")
    if not os.path.isfile(index_path):
        raise HTTPException(status_code=404, detail="Frontend not built")
    return FileResponse(index_path)
