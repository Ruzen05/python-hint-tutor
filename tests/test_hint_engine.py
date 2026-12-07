"""Tests for 3-tier Socratic Hint Engine, LLM rewriter mocks, fallback, and guardrail."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from python_hint_tutor.config import Settings
from python_hint_tutor.models import EvaluationResult, HintTier
from python_hint_tutor.services.curriculum import get_builtin_exercise
from python_hint_tutor.services.evaluator import evaluate_submission
from python_hint_tutor.services.hint_engine import HintEngine, enforce_socratic_guardrail


@pytest.mark.asyncio
async def test_three_progressive_heuristic_hint_tiers(tmp_path: Path) -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None

    buggy_code = (
        "def sum_multiples(n: int) -> int:\n"
        "    total = 0\n"
        "    for num in range(1, n + 1):\n"
        "        if num % 3 == 0 or num % 5 == 0:\n"
        "            total += num\n"
        "        return total\n"
    )
    evaluation = evaluate_submission(ex, buggy_code)
    assert evaluation.passed is False

    engine = HintEngine(Settings(db_path=tmp_path / "t.db", llm_provider="none"))

    h1 = await engine.generate_hint(ex, buggy_code, evaluation, level=1)
    h2 = await engine.generate_hint(ex, buggy_code, evaluation, level=2)
    h3 = await engine.generate_hint(ex, buggy_code, evaluation, level=3)

    assert h1.tier == 1 and h1.tier_name == "nudge"
    assert h2.tier == 2 and h2.tier_name == "guided"
    assert h3.tier == 3 and h3.tier_name == "scaffold"

    assert h1.source == "heuristic"
    assert "```" not in h1.hint_text
    assert "line 6" in h2.hint_text.lower() or "return" in h2.hint_text.lower()
    assert "___" in h3.hint_text
    assert "return total" in h3.hint_text  # scaffold placeholder, not full solution


def test_socratic_guardrail_strips_leaked_complete_solution() -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None

    leaked = (
        "Here is how to fix it:\n"
        "```python\n"
        "def sum_multiples(n: int) -> int:\n"
        "    total = 0\n"
        "    for i in range(1, n + 1):\n"
        "        if i % 3 == 0 or i % 5 == 0:\n"
        "            total += i\n"
        "    return total\n"
        "```\n"
    )
    sanitized, triggered = enforce_socratic_guardrail(leaked, ex, HintTier.GUIDED)
    assert triggered is True
    assert "total += i" not in sanitized
    assert "___" in sanitized
    assert "Socratic guardrail" in sanitized


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "response_payload"),
    [
        (
            "ollama",
            {
                "message": {
                    "content": "Think about what happens on line 6 when return runs inside the loop."
                }
            },
        ),
        (
            "openai",
            {
                "choices": [
                    {
                        "message": {
                            "content": "Check where your return statement sits relative to the for loop."
                        }
                    }
                ]
            },
        ),
        (
            "gemini",
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "Why does your loop exit after examining only the first number?"
                                }
                            ]
                        }
                    }
                ]
            },
        ),
    ],
)
async def test_llm_rewriter_providers_with_mock_transport(
    tmp_path: Path,
    provider: str,
    response_payload: dict[str, object],
) -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=response_payload)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        settings = Settings(
            db_path=tmp_path / "t.db",
            llm_provider=provider,
            llm_model="test-model",
            llm_api_key="test-key",
            llm_base_url="https://mock.llm.local/v1",
        )
        engine = HintEngine(settings, http_client=client)
        evaluation = EvaluationResult(
            passed=False,
            error_type="AssertionError",
            error_message="sum_multiples(10) expected 33, got 0",
            failed_case="sum_multiples(10) expected 33, got 0",
        )
        hint = await engine.generate_hint(
            ex,
            "def sum_multiples(n):\n    return 0\n",
            evaluation,
            level=1,
        )

    assert hint.source == "llm"
    assert hint.guardrail_triggered is False
    assert len(hint.hint_text) > 10


@pytest.mark.asyncio
async def test_llm_rewriter_guardrail_and_heuristic_fallback(tmp_path: Path) -> None:
    ex = get_builtin_exercise("rec_factorial")
    assert ex is not None

    # 1. Mock LLM leaking a complete solution -> guardrail must sanitize it
    leaked_solution = json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "content": (
                            "```python\n"
                            "def factorial(n: int) -> int:\n"
                            "    if n < 0:\n"
                            "        raise ValueError('neg')\n"
                            "    if n <= 1:\n"
                            "        return 1\n"
                            "    return n * factorial(n - 1)\n"
                            "```"
                        )
                    }
                }
            ]
        }
    )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200, text=leaked_solution, headers={"Content-Type": "application/json"}
            )
        )
    ) as leak_client:
        engine = HintEngine(
            Settings(
                db_path=tmp_path / "t1.db",
                llm_provider="openai",
                llm_model="gpt-4o-mini",
                llm_api_key="key",
                llm_base_url="https://mock.local/v1",
            ),
            http_client=leak_client,
        )
        ev = EvaluationResult(passed=False, error_type="RecursionError", error_message="max depth")
        hint = await engine.generate_hint(
            ex, "def factorial(n):\n    return n * factorial(n - 1)\n", ev, level=3
        )
        assert hint.source == "llm"
        assert hint.guardrail_triggered is True
        assert "factorial(n - 1)" not in hint.hint_text

    # 2. Mock LLM HTTP 503 failure -> clean fallback to deterministic heuristic
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(503, text="unavailable"))
    ) as failing_client:
        fallback_engine = HintEngine(
            Settings(
                db_path=tmp_path / "t2.db",
                llm_provider="openai",
                llm_model="gpt-4o-mini",
                llm_api_key="key",
                llm_base_url="https://mock.local/v1",
            ),
            http_client=failing_client,
        )
        ev = EvaluationResult(passed=False, error_type="RecursionError", error_message="max depth")
        fallback_hint = await fallback_engine.generate_hint(
            ex,
            "def factorial(n):\n    return n * factorial(n - 1)\n",
            ev,
            level=2,
        )
        assert fallback_hint.source == "heuristic"
        assert "base case" in fallback_hint.hint_text.lower()
