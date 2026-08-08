"""Audit run job tracking: spawn run_audit.py as a subprocess, track its output."""
import subprocess
import threading
import time
import uuid

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def is_busy() -> bool:
    with _lock:
        return any(job["status"] == "running" for job in _jobs.values())


def start_run(sites_path: str = "config/sites.yaml", out_dir: str = "reports", cwd: str | None = None) -> str:
    if is_busy():
        raise RuntimeError("A run is already in progress")

    run_id = str(uuid.uuid4())
    process = subprocess.Popen(
        ["python", "run_audit.py", "--sites", sites_path, "--out", out_dir],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    with _lock:
        _jobs[run_id] = {
            "process": process,
            "status": "running",
            "log_lines": [],
            "started_at": time.time(),
            "exit_code": None,
        }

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
