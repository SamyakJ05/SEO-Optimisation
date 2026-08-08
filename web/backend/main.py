"""FastAPI app: JSON API + SSE run-trigger + static frontend serving."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from web.backend import db_queries, runs, sites_config

DB_PATH = os.environ.get("AUDIT_DB_PATH", "audit_history.db")
SITES_CONFIG_PATH = os.environ.get("SITES_CONFIG_PATH", "config/sites.yaml")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

app = FastAPI(title="seo-audit-tool")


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


_frontend_dist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
if os.path.isdir(_frontend_dist):
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
