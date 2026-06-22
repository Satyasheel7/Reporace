"""FastAPI backend — Phase 2.

Local equivalent of: Next.js -> FastAPI -> SQS -> Lambda -> DynamoDB ->
SSE in the original doc, minus the AWS pieces:
  - POST /analyze  enqueues a job (here: an asyncio task) and returns a job_id
  - GET  /stream/{job_id}  Server-Sent Events: file list, then rounds as they
                            complete, then the verdict
  - GET  /jobs/{job_id}    full job state as plain JSON (no streaming, handy for testing)
  - GET  /health           liveness check

Run with: uvicorn backend.main:app --reload
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend import db
from backend.job_runner import execute_job

DB_PATH = os.environ.get("REPORACE_DB_PATH", "reporace.db")
STREAM_POLL_INTERVAL_SECONDS = 1.0
STREAM_MAX_POLLS = 180  # ~3 minutes


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(db.init_db, DB_PATH)
    yield


app = FastAPI(title="RepoRace API", version="0.2.0", lifespan=lifespan)

# Permissive for local dev only — Phase 3's Next.js frontend will run on
# a different origin/port. Tighten this before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    github_url: str
    rounds: int = Field(default=3, ge=1, le=6)
    max_files: int = Field(default=40, ge=1, le=150)
    top_n: int = Field(default=12, ge=1, le=30)


class AnalyzeResponse(BaseModel):
    job_id: str


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    job_id = uuid.uuid4().hex
    await asyncio.to_thread(db.create_job, DB_PATH, job_id, req.github_url)

    # Fire-and-continue: the HTTP response returns immediately with a
    # job_id, while this task keeps running in the background. This is
    # standing in for "enqueue to SQS, worker picks it up" — same shape,
    # no separate process.
    asyncio.create_task(
        execute_job(job_id, req.github_url, req.rounds, req.max_files, req.top_n, DB_PATH)
    )
    return AnalyzeResponse(job_id=job_id)


@app.get("/jobs/{job_id}")
async def get_job(job_id: str) -> dict:
    job = await asyncio.to_thread(db.get_job, DB_PATH, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    rounds = await asyncio.to_thread(db.get_rounds, DB_PATH, job_id)
    verdict = await asyncio.to_thread(db.get_verdict, DB_PATH, job_id)
    return {"job": job, "rounds": rounds, "verdict": verdict}


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/stream/{job_id}")
async def stream(job_id: str) -> StreamingResponse:
    job = await asyncio.to_thread(db.get_job, DB_PATH, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")

    async def event_generator():
        seen_round_ids: set[int] = set()
        sent_files = False

        for _ in range(STREAM_MAX_POLLS):
            current_job = await asyncio.to_thread(db.get_job, DB_PATH, job_id)
            if current_job is None:
                yield _sse_event("error", {"error": "job disappeared"})
                return

            if not sent_files and current_job.get("ranked_files"):
                yield _sse_event("files", {"ranked_files": current_job["ranked_files"]})
                sent_files = True

            rounds = await asyncio.to_thread(db.get_rounds, DB_PATH, job_id)
            for r in rounds:
                if r["id"] not in seen_round_ids:
                    seen_round_ids.add(r["id"])
                    yield _sse_event("round", r)

            if current_job["status"] == "error":
                yield _sse_event("error", {"error": current_job["error"]})
                return

            verdict = await asyncio.to_thread(db.get_verdict, DB_PATH, job_id)
            if verdict is not None:
                yield _sse_event("verdict", verdict)
                return

            await asyncio.sleep(STREAM_POLL_INTERVAL_SECONDS)

        yield _sse_event("timeout", {"message": "stream timed out waiting for the debate to finish"})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}