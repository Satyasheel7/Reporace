import pytest

from reporace.core.agents.verdict_parser import parse_verdict
from reporace.core.debate_runner import run_debate
from reporace.core.llm.mock_client import MockLLMClient
from reporace.core.models import RepoSummary


def _summary():
    return RepoSummary(owner="acme", repo="widgets", branch="main", primary_language="Python")


async def test_run_debate_produces_correct_round_count():
    files = {"main.py": "print('hi')", "app/core/utils.py": "def helper(): pass"}
    result = await run_debate(MockLLMClient(), files, _summary(), rounds=3)

    # 3 rounds * 2 agents (skeptic + optimist) per round
    assert len(result.history) == 6
    rounds_seen = sorted({r.round_num for r in result.history})
    assert rounds_seen == [1, 2, 3]

    agents_in_round_1 = [r.agent for r in result.history if r.round_num == 1]
    assert agents_in_round_1 == ["skeptic", "optimist"]


async def test_run_debate_rejects_zero_rounds():
    with pytest.raises(ValueError):
        await run_debate(MockLLMClient(), {}, _summary(), rounds=0)


async def test_run_debate_on_round_callback_fires_per_round():
    files = {"main.py": "print('hi')"}
    seen = []

    async def on_round(round_):
        seen.append((round_.round_num, round_.agent))

    await run_debate(MockLLMClient(), files, _summary(), rounds=2, on_round=on_round)
    assert seen == [(1, "skeptic"), (1, "optimist"), (2, "skeptic"), (2, "optimist")]


async def test_run_debate_produces_parseable_verdict():
    files = {"main.py": "print('hi')"}
    result = await run_debate(MockLLMClient(), files, _summary(), rounds=1)
    assert result.verdict.verdict in ("Ship It", "Fix First", "Rewrite")
    assert result.verdict.confidence in ("High", "Medium", "Low")
    assert len(result.verdict.top_issues) <= 3


# ---------------------------------------------------------------------------
# verdict_parser
# ---------------------------------------------------------------------------

def test_parse_verdict_well_formed():
    text = (
        "VERDICT: Ship It\n"
        "CONFIDENCE: High\n"
        "TOP_3_ISSUES:\n"
        "1. Add input validation\n"
        "2. Add retries to the HTTP client\n"
        "3. Add a health check endpoint\n"
        "REASONING: The codebase is solid overall with minor gaps.\n"
    )
    verdict = parse_verdict(text)
    assert verdict.verdict == "Ship It"
    assert verdict.confidence == "High"
    assert verdict.top_issues == [
        "Add input validation",
        "Add retries to the HTTP client",
        "Add a health check endpoint",
    ]
    assert "solid overall" in verdict.reasoning


def test_parse_verdict_handles_missing_fields_gracefully():
    verdict = parse_verdict("some unexpected garbage output")
    assert verdict.verdict == "Unknown"
    assert verdict.confidence == "Unknown"
    assert verdict.top_issues == []