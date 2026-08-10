"""Audit run job tracking: spawn run_audit.py as a subprocess, track its output."""
import subprocess
import sys
import threading
import time
import uuid

# Assumes a single uvicorn worker process — job state is not shared across
# workers. Do not run this app with --workers > 1.
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def is_busy() -> bool:
    with _lock:
        return any(job["status"] == "running" for job in _jobs.values())


def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None, domain: str | None = None, adhoc_url: str | None = None) -> str:
    run_id = str(uuid.uuid4())
    with _lock:
        if any(job["status"] == "running" for job in _jobs.values()):
            raise RuntimeError("A run is already in progress")
        _jobs[run_id] = {
            "process": None,
            "status": "running",
            "log_lines": [],
            "started_at": time.time(),
            "exit_code": None,
        }

    command = [sys.executable, "run_audit.py", "--sites", sites_path, "--out", out_dir]
    if domain:
        command += ["--domain", domain]
    if adhoc_url:
        command += ["--adhoc-url", adhoc_url]

    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except Exception:
        # Popen itself failed (bad interpreter path, permissions, etc.) — the job was
        # already reserved as "running" above; without this cleanup it would stay stuck
        # that way forever, permanently blocking every future start_run call.
        with _lock:
            del _jobs[run_id]
        raise

    with _lock:
        _jobs[run_id]["process"] = process

    thread = threading.Thread(target=_pump_output, args=(run_id,), daemon=True)
    thread.start()
    return run_id


def _pump_output(run_id: str) -> None:
    job = _jobs[run_id]
    process = job["process"]
    for line in process.stdout:
        with _lock:
            job["log_lines"].append(line.rstrip("\n"))
    process.wait()
    with _lock:
        job["status"] = "done"
        job["exit_code"] = process.returncode


def get_job(run_id: str) -> dict | None:
    with _lock:
        return _jobs.get(run_id)


def stream_lines_from(run_id: str, start_index: int = 0):
    """Generator yielding new log lines as they appear, then a final done marker."""
    while True:
        job = get_job(run_id)
        if job is None:
            return
        with _lock:
            new_lines = job["log_lines"][start_index:]
            start_index = len(job["log_lines"])
            status = job["status"]
            exit_code = job["exit_code"]
        for line in new_lines:
            yield {"event": "log", "data": line}
        if status == "done":
            yield {"event": "done", "data": str(exit_code)}
            return
        time.sleep(0.3)
