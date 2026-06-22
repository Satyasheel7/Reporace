"""SQLite-backed job store — Phase 2's stand-in for SQS (job intake) and
DynamoDB (round/verdict persistence).

Plain sync `sqlite3`, always called via `asyncio.to_thread` from the
FastAPI layer so it never blocks the event loop. A connection is opened
and closed per call rather than held open — fine at this scale, and it
avoids any cross-task connection-sharing headaches.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from reporace.core.models import DebateRound, Verdict

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    repo_url TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    ranked_files TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    round_num INTEGER NOT NULL,
    agent TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verdicts (
    job_id TEXT PRIMARY KEY,
    verdict TEXT NOT NULL,
    confidence TEXT NOT NULL,
    top_issues TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    raw_judge_output TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


@contextmanager
def _connect(db_path: str):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: str) -> None:
    with _connect(db_path) as conn:
        conn.executescript(_SCHEMA)


def create_job(db_path: str, job_id: str, repo_url: str) -> None:
    now = _now()
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO jobs (job_id, repo_url, status, error, created_at, updated_at) "
            "VALUES (?, ?, 'pending', NULL, ?, ?)",
            (job_id, repo_url, now, now),
        )


def update_job_status(db_path: str, job_id: str, status: str) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE job_id = ?",
            (status, _now(), job_id),
        )


def mark_job_error(db_path: str, job_id: str, error: str) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET status = 'error', error = ?, updated_at = ? WHERE job_id = ?",
            (error, _now(), job_id),
        )


def update_ranked_files(db_path: str, job_id: str, ranked_files: list[dict]) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET ranked_files = ?, updated_at = ? WHERE job_id = ?",
            (json.dumps(ranked_files), _now(), job_id),
        )


def get_job(db_path: str, job_id: str) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["ranked_files"] = json.loads(data["ranked_files"]) if data["ranked_files"] else None
    return data


def insert_round(db_path: str, job_id: str, round_: DebateRound) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO rounds (job_id, round_num, agent, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (job_id, round_.round_num, round_.agent, round_.content, _now()),
        )


def get_rounds(db_path: str, job_id: str) -> list[dict]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM rounds WHERE job_id = ? ORDER BY id ASC", (job_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def insert_verdict(db_path: str, job_id: str, verdict: Verdict, raw_judge_output: str) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO verdicts "
            "(job_id, verdict, confidence, top_issues, reasoning, raw_judge_output, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                job_id,
                verdict.verdict,
                verdict.confidence,
                json.dumps(verdict.top_issues),
                verdict.reasoning,
                raw_judge_output,
                _now(),
            ),
        )


def get_verdict(db_path: str, job_id: str) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM verdicts WHERE job_id = ?", (job_id,)).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["top_issues"] = json.loads(data["top_issues"])
    return data