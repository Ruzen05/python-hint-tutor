"""Tests for topic mastery struggle scoring, SQLite persistence, and FastAPI endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from python_hint_tutor.config import Settings
from python_hint_tutor.db import Database
from python_hint_tutor.services.curriculum import get_builtin_exercises
from python_hint_tutor.services.evaluator import evaluate_submission
from python_hint_tutor.services.mastery import (
    compute_struggle_score,
    get_struggle_report,
    record_attempt_and_update_stats,
    record_hint_usage,
)
from python_hint_tutor.web import create_app


@pytest.mark.asyncio
async def test_mastery_tracks_failures_hints_and_solves(tmp_path: Path) -> None:
    db_path = tmp_path / "mastery.db"
    async with Database(db_path) as db:
        await db.sync_exercises(get_builtin_exercises())
        ex = await db.get_exercise("exc_safe_divide")
        assert ex is not None

        bad_code = "def safe_divide(a, b, default=None):\n    return a / b\n"
        bad_eval = evaluate_submission(ex, bad_code)
        assert bad_eval.passed is False

        stats_after_fail = await record_attempt_and_update_stats(db, ex, bad_code, bad_eval)
        assert stats_after_fail.attempts == 1
        assert stats_after_fail.failures == 1
        assert stats_after_fail.solved == 0
        assert stats_after_fail.struggle_score > 0

        stats_after_hint = await record_hint_usage(
            db, ex, bad_code, hint_level=2, error_type=bad_eval.error_type
        )
        assert stats_after_hint.hints_used == 1
        assert stats_after_hint.struggle_score > stats_after_fail.struggle_score

        good_code = (
            "def safe_divide(a, b, default=None):\n"
            "    try:\n"
            "        return a / b\n"
            "    except (ZeroDivisionError, TypeError):\n"
            "        return default\n"
        )
        good_eval = evaluate_submission(ex, good_code)
        assert good_eval.passed is True

        stats_after_solve = await record_attempt_and_update_stats(db, ex, good_code, good_eval)
        assert stats_after_solve.attempts == 2
        assert stats_after_solve.failures == 1
        assert stats_after_solve.solved == 1
        assert stats_after_solve.struggle_score < stats_after_hint.struggle_score

        report = await get_struggle_report(db)
        assert "exceptions" in report.weakest_topics
        assert report.recommended_exercise is not None
        assert report.recommended_exercise.topic == "exceptions"
        assert report.recommended_exercise.id == "exc_parse_positive_ints"


def test_compute_struggle_score_bounds() -> None:
    assert compute_struggle_score(0, 0, 0, 0, None) == 0.0
    high = compute_struggle_score(5, 5, 6, 0, None)
    low = compute_struggle_score(5, 0, 0, 2, None)
    assert high > low
    assert 0.0 <= low <= 100.0
    assert 0.0 <= high <= 100.0


def test_fastapi_web_endpoints(tmp_path: Path) -> None:
    settings = Settings(db_path=tmp_path / "web.db", llm_provider="none")
    app = create_app(settings=settings)

    with TestClient(app) as client:
        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "Python Hint Tutor" in html_res.text

        health_res = client.get("/health")
        assert health_res.status_code == 200
        health_json = health_res.json()
        assert health_json["status"] == "ok"
        assert health_json["exercises_loaded"] == 16

        ex_res = client.get("/api/exercises", params={"topic": "comprehensions"})
        assert ex_res.status_code == 200
        exercises = ex_res.json()
        assert len(exercises) == 2

        # Submit failing code
        fail_submit = client.post(
            "/api/submit",
            json={
                "exercise_id": "comp_even_squares",
                "code": "def even_squares(numbers):\n    return [n for n in numbers]\n",
            },
        )
        assert fail_submit.status_code == 200
        fail_body = fail_submit.json()
        assert fail_body["evaluation"]["passed"] is False
        assert fail_body["topic_stats"]["failures"] == 1

        # Request Tier 2 hint
        hint_res = client.post(
            "/api/hint",
            json={
                "exercise_id": "comp_even_squares",
                "code": "def even_squares(numbers):\n    return [n for n in numbers]\n",
                "level": 2,
            },
        )
        assert hint_res.status_code == 200
        hint_body = hint_res.json()
        assert hint_body["hint"]["tier"] == 2
        assert hint_body["hint"]["tier_name"] == "guided"
        assert hint_body["topic_stats"]["hints_used"] == 1

        # Submit passing solution
        pass_submit = client.post(
            "/api/submit",
            json={
                "exercise_id": "comp_even_squares",
                "code": "def even_squares(numbers):\n    return [n ** 2 for n in numbers if n % 2 == 0]\n",
            },
        )
        assert pass_submit.status_code == 200
        pass_body = pass_submit.json()
        assert pass_body["evaluation"]["passed"] is True
        assert pass_body["topic_stats"]["solved"] == 1

        # Check struggles endpoint
        struggle_res = client.get("/api/struggles")
        assert struggle_res.status_code == 200
        struggle_body = struggle_res.json()
        assert struggle_body["total_attempts"] == 2
        assert struggle_body["total_solved"] == 1
        assert len(struggle_body["topics"]) == 8
