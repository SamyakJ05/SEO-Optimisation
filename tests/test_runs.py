import sys
from unittest.mock import MagicMock

import pytest

from web.backend import runs


@pytest.fixture(autouse=True)
def clear_jobs():
    runs._jobs.clear()
    yield
    runs._jobs.clear()


def test_start_run_constructs_correct_command_and_registers_job(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)

    # Mock threading.Thread itself so the background pump never actually runs during
    # this test — with a real thread, an empty stdout iterator plus a non-blocking
    # mocked process.wait() lets _pump_output race to "done" before the assertion
    # below runs. This test is about command construction and job registration, not
    # about the pump's timing (that's covered separately by
    # test_pump_output_appends_lines_and_marks_done, which calls _pump_output
    # synchronously).
    mock_thread = MagicMock()
    mock_thread_class = MagicMock(return_value=mock_thread)
    monkeypatch.setattr(runs.threading, "Thread", mock_thread_class)

    run_id = runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo")

    mock_popen.assert_called_once()
    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports"]
    assert kwargs["cwd"] == "/repo"
    assert run_id in runs._jobs
    assert runs._jobs[run_id]["status"] == "running"
    mock_thread.start.assert_called_once()


def test_start_run_raises_when_busy(monkeypatch):
    runs._jobs["existing"] = {
        "process": MagicMock(), "status": "running", "log_lines": [], "started_at": 0, "exit_code": None,
    }

    with pytest.raises(RuntimeError):
        runs.start_run()


def test_pump_output_appends_lines_and_marks_done():
    mock_process = MagicMock()
    mock_process.stdout = iter(["hello", "world"])
    mock_process.returncode = 0
    runs._jobs["r1"] = {"process": mock_process, "status": "running", "log_lines": [], "started_at": 0, "exit_code": None}

    runs._pump_output("r1")

    job = runs.get_job("r1")
    assert job["log_lines"] == ["hello", "world"]
    assert job["status"] == "done"
    assert job["exit_code"] == 0


def test_get_job_returns_none_for_unknown_id():
    assert runs.get_job("nonexistent") is None


def test_stream_lines_from_yields_log_then_done_for_completed_job():
    runs._jobs["r2"] = {
        "process": MagicMock(), "status": "done", "log_lines": ["a", "b"], "started_at": 0, "exit_code": 0,
    }

    events = list(runs.stream_lines_from("r2", start_index=0))

    assert events == [
        {"event": "log", "data": "a"},
        {"event": "log", "data": "b"},
        {"event": "done", "data": "0"},
    ]


def test_stream_lines_from_returns_nothing_for_unknown_run_id():
    events = list(runs.stream_lines_from("nonexistent"))
    assert events == []


def test_start_run_second_call_raises_before_first_pump_starts(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)

    mock_thread = MagicMock()
    mock_thread_class = MagicMock(return_value=mock_thread)
    monkeypatch.setattr(runs.threading, "Thread", mock_thread_class)

    first_run_id = runs.start_run()

    assert runs._jobs[first_run_id]["status"] == "running"
    assert runs._jobs[first_run_id]["process"] is mock_process

    with pytest.raises(RuntimeError):
        runs.start_run()


def test_start_run_cleans_up_reservation_when_popen_fails(monkeypatch):
    def raise_on_popen(*args, **kwargs):
        raise FileNotFoundError("python not found")
    monkeypatch.setattr(runs.subprocess, "Popen", raise_on_popen)

    with pytest.raises(FileNotFoundError):
        runs.start_run()

    assert runs._jobs == {}


def test_start_run_includes_domain_flag_when_provided(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)
    mock_thread = MagicMock()
    monkeypatch.setattr(runs.threading, "Thread", MagicMock(return_value=mock_thread))

    runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo", domain="example.com")

    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports", "--domain", "example.com"]


def test_start_run_omits_domain_flag_when_not_provided(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)
    mock_thread = MagicMock()
    monkeypatch.setattr(runs.threading, "Thread", MagicMock(return_value=mock_thread))

    runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo")

    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports"]


def test_start_run_includes_adhoc_url_flag_when_provided(monkeypatch):
    mock_process = MagicMock()
    mock_process.stdout = iter([])
    mock_process.returncode = 0
    mock_popen = MagicMock(return_value=mock_process)
    monkeypatch.setattr(runs.subprocess, "Popen", mock_popen)
    mock_thread = MagicMock()
    monkeypatch.setattr(runs.threading, "Thread", MagicMock(return_value=mock_thread))

    runs.start_run(sites_path="config/sites.yaml", out_dir="reports", cwd="/repo", adhoc_url="https://example.com")

    args, kwargs = mock_popen.call_args
    assert args[0] == [sys.executable, "run_audit.py", "--sites", "config/sites.yaml", "--out", "reports", "--adhoc-url", "https://example.com"]
