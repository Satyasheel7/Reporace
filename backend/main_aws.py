"""FastAPI backend — Phase 4 (AWS) variant. Deployed on EC2.

Identical API shape to backend/main.py (Phase 2), but:
  - POST /analyze writes the job to DynamoDB and sends it to SQS instead
    of spawning an in-process asyncio task
  - GET /jobs/{job_id} and /stream/{job_id} read from DynamoDB instead
    of SQLite
  - The actual debate work happens in the Lambda worker (lambda_handler.py),
    triggered by the SQS message this file sends — not in this process

Keep backend/main.py for local dev (SQLite + mock LLM, no AWS needed).
This file is what actually runs on EC2.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from reporace.aws import dynamo_client as db
from reporace.aws import sqs_client

STREAM_POLL_INTERVAL_SECONDS = 1.0
STREAM_MAX_POLLS = 180  # ~3 minutes

# Comma-separated list of allowed frontend origins, e.g.
# "https://reporace.vercel.app,http://localhost:3000"
_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("REPORACE_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

app = FastAPI(title="RepoRace API (AWS)", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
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
    await asyncio.to_thread(db.create_job, job_id, req.github_url)
    await asyncio.to_thread(
        sqs_client.send_job, job_id, req.github_url, req.rounds, req.max_files, req.top_n
    )
    return AnalyzeResponse(job_id=job_id)

@app.get("/jobs/{job_id}")
async def get_job(job_id: str) -> dict:
    job = await asyncio.to_thread(db.get_job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    rounds = await asyncio.to_thread(db.get_rounds, job_id)
    verdict = await asyncio.to_thread(db.get_verdict, job_id)
    return {"job": job, "rounds": rounds, "verdict": verdict}

def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"

@app.get("/stream/{job_id}")
async def stream(job_id: str) -> StreamingResponse:
    job = await asyncio.to_thread(db.get_job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")

    async def event_generator():
        seen_round_ids: set[int] = set()
        sent_files = False

        for _ in range(STREAM_MAX_POLLS):
            current_job = await asyncio.to_thread(db.get_job, job_id)
            if current_job is None:
                yield _sse_event("error", {"error": "job disappeared"})
                return

            if not sent_files and current_job.get("ranked_files"):
                yield _sse_event("files", {"ranked_files": current_job["ranked_files"]})
                sent_files = True

            rounds = await asyncio.to_thread(db.get_rounds, job_id)
            for r in rounds:
                if r["id"] not in seen_round_ids:
                    seen_round_ids.add(r["id"])
                    yield _sse_event("round", r)

            if current_job["status"] == "error":
                yield _sse_event("error", {"error": current_job["error"]})
                return

            verdict = await asyncio.to_thread(db.get_verdict, job_id)
            if verdict is not None:
                yield _sse_event("verdict", verdict)
                return

            await asyncio.sleep(STREAM_POLL_INTERVAL_SECONDS)

        yield _sse_event("timeout", {"message": "stream timed out waiting for the debate to finish"})

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
