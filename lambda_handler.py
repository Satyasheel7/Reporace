"""Lambda entrypoint, triggered by SQS. Same fetch -> rank -> debate ->
persist logic as backend/job_runner.py (Phase 2), pointed at DynamoDB +
Bedrock instead of SQLite + the mock client.

SQS can deliver a batch of messages per invocation; each is processed
independently. A genuinely unexpected exception is re-raised after
recording the error, so SQS's own retry/DLQ mechanism handles it —
we don't hand-roll retry logic here. GitHubFetchError (bad URL, rate
limit, etc.) is NOT re-raised, since retrying immediately into the
same rate limit/bad URL is pointless; it's recorded as a job error and
left alone.
"""
from __future__ import annotations

import asyncio
import json

from reporace.aws import dynamo_client as db
from reporace.core.debate_runner import run_debate
from reporace.core.file_ranker import rank_files
from reporace.core.github_parser import GitHubFetchError, fetch_repo_files
from reporace.core.llm.bedrock_client import BedrockLLMClient
from reporace.core.models import DebateRound

async def _process_job(payload: dict) -> None:
    job_id = payload["job_id"]
    repo_url = payload["repo_url"]
    rounds = payload.get("rounds", 3)
    max_files = payload.get("max_files", 40)
    top_n = payload.get("top_n", 12)

    try:
        db.update_job_status(job_id, "fetching")
        repo_summary, file_tree = await fetch_repo_files(repo_url, max_files=max_files)

        if not file_tree:
            db.mark_job_error(
                job_id,
                "No candidate source files found (check the repo has "
                ".py/.js/.ts files outside excluded dirs).",
            )
            return

        ranked = rank_files(file_tree, top_n=top_n)
        selected_files = {rf.path: rf.content for rf in ranked}
        db.update_ranked_files(job_id, [rf.to_dict() for rf in ranked])
        db.update_job_status(job_id, "debating")

        async def on_round(round_: DebateRound) -> None:
            db.insert_round(job_id, round_)

        llm_client = BedrockLLMClient()
        result = await run_debate(
            llm_client,
            files=selected_files,
            repo_summary=repo_summary,
            rounds=rounds,
            ranked_files=ranked,
            on_round=on_round,
        )

        db.insert_verdict(job_id, result.verdict, result.raw_judge_output)
        db.update_job_status(job_id, "done")

    except GitHubFetchError as exc:
        db.mark_job_error(job_id, str(exc))
    except Exception as exc:  # noqa: BLE001
        db.mark_job_error(job_id, f"Internal error: {exc}")
        raise

def handler(event: dict, context) -> None:
    """Lambda entrypoint. `event` is an SQS event with one or more records."""
    for record in event.get("Records", []):
        payload = json.loads(record["body"])
        asyncio.run(_process_job(payload))
