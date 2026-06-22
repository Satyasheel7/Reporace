"""Background job execution: fetch -> rank -> debate -> persist.

This is the direct local equivalent of the original R&D doc's Lambda
worker — same logic, just invoked as an asyncio task inside the
FastAPI process instead of an SQS-triggered Lambda. Swapping in the
real queue/worker later (Phase 4) means moving this function's body
into a Lambda handler and swapping `MockLLMClient` for a Bedrock
client; nothing in `reporace/core` changes.
"""
from __future__ import annotations

import asyncio

from backend import db
from reporace.core.debate_runner import run_debate
from reporace.core.file_ranker import rank_files
from reporace.core.github_parser import GitHubFetchError, fetch_repo_files
from reporace.core.llm.mock_client import MockLLMClient
from reporace.core.models import DebateRound


async def execute_job(
    job_id: str,
    repo_url: str,
    rounds: int,
    max_files: int,
    top_n: int,
    db_path: str,
) -> None:
    try:
        await asyncio.to_thread(db.update_job_status, db_path, job_id, "fetching")
        repo_summary, file_tree = await fetch_repo_files(repo_url, max_files=max_files)

        if not file_tree:
            await asyncio.to_thread(
                db.mark_job_error, db_path, job_id,
                "No candidate source files found (check the repo has "
                ".py/.js/.ts files outside excluded dirs).",
            )
            return

        ranked = rank_files(file_tree, top_n=top_n)
        selected_files = {rf.path: rf.content for rf in ranked}

        await asyncio.to_thread(
            db.update_ranked_files, db_path, job_id, [rf.to_dict() for rf in ranked]
        )
        await asyncio.to_thread(db.update_job_status, db_path, job_id, "debating")

        async def on_round(round_: DebateRound) -> None:
            await asyncio.to_thread(db.insert_round, db_path, job_id, round_)

        llm_client = MockLLMClient()
        result = await run_debate(
            llm_client,
            files=selected_files,
            repo_summary=repo_summary,
            rounds=rounds,
            ranked_files=ranked,
            on_round=on_round,
        )

        await asyncio.to_thread(
            db.insert_verdict, db_path, job_id, result.verdict, result.raw_judge_output
        )
        await asyncio.to_thread(db.update_job_status, db_path, job_id, "done")

    except GitHubFetchError as exc:
        await asyncio.to_thread(db.mark_job_error, db_path, job_id, str(exc))
    except Exception as exc:  # noqa: BLE001 - last-resort guard so a job
        # never gets stuck showing "fetching"/"debating" forever on an
        # unexpected error.
        await asyncio.to_thread(db.mark_job_error, db_path, job_id, f"Internal error: {exc}")