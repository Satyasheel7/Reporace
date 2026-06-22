"""Tests for the Phase 2 FastAPI backend.

`fetch_repo_files` is monkeypatched so these tests never touch the
network or GitHub's rate limit — they exercise the API/DB/orchestration
wiring, not GitHub itself (that's github_parser's own test file's job).
"""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

import backend.job_runner as job_runner_module
import backend.main as main_module
from reporace.core.models import RepoSummary


async def _fake_fetch_repo_files(github_url, token=None, max_files=60):
    summary = RepoSummary(
        owner="acme", repo="widgets", branch="main", primary_language="Python",
        total_files_in_tree=2, candidate_files_considered=2,
    )
    file_tree = {
        "main.py": "from app.core.utils import helper\nhelper()\n",
        "app/core/utils.py": "def helper():\n    pass\n",
    }
    return summary, file_tree


async def _fake_fetch_repo_files_empty(github_url, token=None, max_files=60):
    summary = RepoSummary(owner="acme", repo="empty", branch="main")
    return summary, {}


def _wait_for_status(client: TestClient, job_id: str, terminal_statuses=("done", "error"), timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    data = None
    while time.monotonic() < deadline:
        resp = client.get(f"/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["job"]["status"] in terminal_statuses:
            return data
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not reach a terminal status in time: {data}")


def test_health(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "health.db"))
    with TestClient(main_module.app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_analyze_runs_full_job_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "jobs.db"))
    monkeypatch.setattr(job_runner_module, "fetch_repo_files", _fake_fetch_repo_files)

    with TestClient(main_module.app) as client:
        resp = client.post("/analyze", json={"github_url": "acme/widgets", "rounds": 1})
        assert resp.status_code == 200
        job_id = resp.json()["job_id"]
        assert job_id

        data = _wait_for_status(client, job_id)

        assert data["job"]["status"] == "done"
        assert data["job"]["repo_url"] == "acme/widgets"
        assert data["job"]["ranked_files"] is not None
        assert len(data["job"]["ranked_files"]) == 2
        # 1 round * 2 agents (skeptic + optimist)
        assert len(data["rounds"]) == 2
        assert data["rounds"][0]["agent"] == "skeptic"
        assert data["rounds"][1]["agent"] == "optimist"

        assert data["verdict"] is not None
        assert data["verdict"]["verdict"] in ("Ship It", "Fix First", "Rewrite")
        assert isinstance(data["verdict"]["top_issues"], list)


def test_analyze_with_no_candidate_files_marks_job_error(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "empty.db"))
    monkeypatch.setattr(job_runner_module, "fetch_repo_files", _fake_fetch_repo_files_empty)

    with TestClient(main_module.app) as client:
        resp = client.post("/analyze", json={"github_url": "acme/empty"})
        job_id = resp.json()["job_id"]

        data = _wait_for_status(client, job_id)
        assert data["job"]["status"] == "error"
        assert "No candidate source files" in data["job"]["error"]


def test_jobs_404_for_unknown_id(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "unknown.db"))
    with TestClient(main_module.app) as client:
        resp = client.get("/jobs/does-not-exist")
        assert resp.status_code == 404


def test_analyze_rejects_invalid_rounds(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "validation.db"))
    with TestClient(main_module.app) as client:
        resp = client.post("/analyze", json={"github_url": "acme/widgets", "rounds": 0})
        assert resp.status_code == 422  # pydantic validation: rounds must be >= 1


def test_stream_emits_rounds_then_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DB_PATH", str(tmp_path / "stream.db"))
    monkeypatch.setattr(job_runner_module, "fetch_repo_files", _fake_fetch_repo_files)

    with TestClient(main_module.app) as client:
        resp = client.post("/analyze", json={"github_url": "acme/widgets", "rounds": 1})
        job_id = resp.json()["job_id"]

        # Give the background task a moment to finish before opening the
        # stream, so this test doesn't depend on exact SSE timing.
        _wait_for_status(client, job_id)

        with client.stream("GET", f"/stream/{job_id}") as response:
            assert response.status_code == 200
            events = []
            current_event = None
            for line in response.iter_lines():
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                elif line.startswith("data:") and current_event:
                    events.append(current_event)
                    if current_event == "verdict":
                        break

        assert events.count("files") == 1
        assert events.count("round") == 2
        assert events[-1] == "verdict"
        # files event must come before the rounds, matching the real
        # pipeline order (rank -> debate)
        assert events.index("files") < events.index("round")