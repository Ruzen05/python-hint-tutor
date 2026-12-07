"""Topic mastery scoring, struggle detection, and exercise recommendation."""

from __future__ import annotations

from datetime import UTC, datetime

from python_hint_tutor.db import Database, utc_now_iso
from python_hint_tutor.models import (
    TOPIC_LABELS,
    EvaluationResult,
    Exercise,
    StruggleReport,
    TopicStats,
)


def compute_struggle_score(
    attempts: int,
    failures: int,
    hints_used: int,
    solved: int,
    last_practiced_at: str | None,
    now: datetime | None = None,
) -> float:
    """Compute a 0.0–100.0 struggle score from failure ratio, hints-per-solve, and recency.

    Higher scores indicate greater learner struggle:
    - Unpracticed topics (`attempts == 0` and `hints_used == 0`) score `0.0`.
    - Failure ratio (`failures / attempts`) contributes up to 50 points.
    - Hints-per-solve pressure (`hints_used / max(solved, 1)`) contributes up to 35 points.
    - Recency factor adds up to 15 points when recent practice still has unresolved failures/hints,
      decaying over 14 days so older struggles fade as time passes.
    """
    if attempts == 0 and hints_used == 0:
        return 0.0

    failure_ratio = (failures / attempts) if attempts > 0 else 0.0
    failure_component = failure_ratio * 50.0

    hints_per_solve = hints_used / max(solved, 1)
    # Saturates around 3 hints per solve
    hint_component = min(hints_per_solve / 3.0, 1.0) * 35.0

    # Recency factor: stronger if practiced recently AND still struggling (unsolved or high failure ratio)
    recency_weight = 0.0
    if last_practiced_at:
        try:
            practiced_dt = datetime.fromisoformat(last_practiced_at)
            if practiced_dt.tzinfo is None:
                practiced_dt = practiced_dt.replace(tzinfo=UTC)
            ref_now = now or datetime.now(UTC)
            days_ago = max(0.0, (ref_now - practiced_dt).total_seconds() / 86400.0)
            freshness = max(0.0, 1.0 - (days_ago / 14.0))
            unresolved_pressure = min(1.0, (failures + hints_used) / max(attempts + solved * 2, 1))
            recency_weight = freshness * unresolved_pressure * 15.0
        except ValueError:
            recency_weight = 0.0

    raw_score = failure_component + hint_component + recency_weight
    return round(max(0.0, min(100.0, raw_score)), 2)


async def record_attempt_and_update_stats(
    db: Database,
    exercise: Exercise,
    code: str,
    evaluation: EvaluationResult,
) -> TopicStats:
    """Log a submission attempt and update per-topic mastery statistics."""
    now_iso = utc_now_iso()
    prior_solved_ids = await db.get_solved_exercise_ids()
    newly_solved = evaluation.passed and (exercise.id not in prior_solved_ids)

    await db.log_attempt(
        exercise_id=exercise.id,
        topic=exercise.topic,
        code_submitted=code,
        passed=evaluation.passed,
        error_type=evaluation.error_type,
        hint_level=0,
        created_at=now_iso,
    )

    current = await db.get_topic_stats(exercise.topic)
    attempts = current.attempts + 1
    failures = current.failures + (0 if evaluation.passed else 1)
    solved = current.solved + (1 if newly_solved else 0)
    hints_used = current.hints_used

    score = compute_struggle_score(
        attempts=attempts,
        failures=failures,
        hints_used=hints_used,
        solved=solved,
        last_practiced_at=now_iso,
    )

    updated = TopicStats(
        topic=exercise.topic,
        topic_label=TOPIC_LABELS.get(exercise.topic, exercise.topic),
        attempts=attempts,
        failures=failures,
        hints_used=hints_used,
        solved=solved,
        struggle_score=score,
        last_practiced_at=now_iso,
    )
    await db.upsert_topic_stats(updated)
    return updated


async def record_hint_usage(
    db: Database,
    exercise: Exercise,
    code: str,
    hint_level: int,
    error_type: str | None = None,
) -> TopicStats:
    """Log a hint request and update ``hints_used`` and ``struggle_score``."""
    now_iso = utc_now_iso()
    await db.log_attempt(
        exercise_id=exercise.id,
        topic=exercise.topic,
        code_submitted=code,
        passed=False,
        error_type=error_type,
        hint_level=hint_level,
        created_at=now_iso,
    )

    current = await db.get_topic_stats(exercise.topic)
    hints_used = current.hints_used + 1

    score = compute_struggle_score(
        attempts=current.attempts,
        failures=current.failures,
        hints_used=hints_used,
        solved=current.solved,
        last_practiced_at=now_iso,
    )

    updated = TopicStats(
        topic=exercise.topic,
        topic_label=TOPIC_LABELS.get(exercise.topic, exercise.topic),
        attempts=current.attempts,
        failures=current.failures,
        hints_used=hints_used,
        solved=current.solved,
        struggle_score=score,
        last_practiced_at=now_iso,
    )
    await db.upsert_topic_stats(updated)
    return updated


async def recommend_next_exercise(
    db: Database,
    topic_stats: list[TopicStats] | None = None,
) -> Exercise | None:
    """Pick an unsolved exercise prioritizing the topic with the highest struggle score."""
    stats = topic_stats if topic_stats is not None else await db.list_topic_stats()
    exercises = await db.list_exercises()
    if not exercises:
        return None

    unsolved = [ex for ex in exercises if not ex.solved]
    if not unsolved:
        return exercises[0]

    # Prioritize practiced topics with highest struggle_score that still have unsolved exercises
    ranked_topics = sorted(
        stats,
        key=lambda s: (s.struggle_score, s.failures, s.hints_used),
        reverse=True,
    )
    for st in ranked_topics:
        if st.struggle_score > 0:
            for ex in unsolved:
                if ex.topic == st.topic:
                    return ex

    # Fallback: first unsolved exercise in curriculum order
    return unsolved[0]


async def get_struggle_report(db: Database) -> StruggleReport:
    """Build the complete mastery report sorted by highest struggle score."""
    stats = await db.list_topic_stats()
    sorted_stats = sorted(
        stats,
        key=lambda s: (s.struggle_score, s.failures, s.hints_used),
        reverse=True,
    )
    weakest = [s.topic for s in sorted_stats if s.struggle_score > 0][:3]
    recommended = await recommend_next_exercise(db, sorted_stats)
    total_attempts = sum(s.attempts for s in sorted_stats)
    total_solved = sum(s.solved for s in sorted_stats)

    return StruggleReport(
        topics=sorted_stats,
        weakest_topics=weakest,
        recommended_exercise=recommended,
        total_attempts=total_attempts,
        total_solved=total_solved,
    )
