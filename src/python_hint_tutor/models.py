"""Domain models and API schemas for python-hint-tutor."""

from __future__ import annotations

from enum import IntEnum
from typing import Literal

from pydantic import BaseModel, Field

CORE_TOPICS: tuple[str, ...] = (
    "variables_types",
    "conditionals",
    "loops",
    "lists_dicts",
    "functions",
    "recursion",
    "exceptions",
    "comprehensions",
)

TOPIC_LABELS: dict[str, str] = {
    "variables_types": "Variables & Types",
    "conditionals": "Conditionals",
    "loops": "Loops",
    "lists_dicts": "Lists & Dictionaries",
    "functions": "Functions",
    "recursion": "Recursion",
    "exceptions": "Exceptions",
    "comprehensions": "Comprehensions",
}


class HintTier(IntEnum):
    """Progressive Socratic hint levels."""

    NUDGE = 1
    GUIDED = 2
    SCAFFOLD = 3

    @property
    def label(self) -> str:
        """Return the lowercase tier identifier."""
        return {
            HintTier.NUDGE: "nudge",
            HintTier.GUIDED: "guided",
            HintTier.SCAFFOLD: "scaffold",
        }[self]


class Exercise(BaseModel):
    """Curated Python practice exercise."""

    id: str
    topic: str
    title: str
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    prompt: str
    starter_code: str
    concept_notes: str
    tests_code: str
    function_name: str
    solved: bool = False


class EvaluationResult(BaseModel):
    """Result from static AST check and isolated subprocess test runner."""

    passed: bool
    error_type: str | None = None
    error_message: str | None = None
    failed_case: str | None = None
    stdout: str = ""
    duration_ms: float = 0.0


class HintResult(BaseModel):
    """Generated Socratic hint response."""

    exercise_id: str
    tier: int = Field(ge=1, le=3)
    tier_name: Literal["nudge", "guided", "scaffold"]
    hint_text: str
    concept_note: str
    detected_issue: str
    source: Literal["heuristic", "llm"] = "heuristic"
    guardrail_triggered: bool = False


class TopicStats(BaseModel):
    """Aggregated practice and struggle metrics for a single topic."""

    topic: str
    topic_label: str
    attempts: int = 0
    failures: int = 0
    hints_used: int = 0
    solved: int = 0
    struggle_score: float = 0.0
    last_practiced_at: str | None = None


class StruggleReport(BaseModel):
    """Overall learner mastery summary and next recommended exercise."""

    topics: list[TopicStats]
    weakest_topics: list[str]
    recommended_exercise: Exercise | None = None
    total_attempts: int = 0
    total_solved: int = 0


class SubmitRequest(BaseModel):
    """Payload for evaluating a learner's code submission."""

    exercise_id: str
    code: str


class SubmitResponse(BaseModel):
    """Evaluation outcome together with updated topic mastery metrics."""

    exercise_id: str
    topic: str
    evaluation: EvaluationResult
    topic_stats: TopicStats


class HintRequest(BaseModel):
    """Payload for requesting a progressive Socratic hint."""

    exercise_id: str
    code: str
    level: int = Field(default=1, ge=1, le=3)


class HintResponse(BaseModel):
    """Hint output together with updated topic mastery metrics."""

    hint: HintResult
    evaluation: EvaluationResult
    topic_stats: TopicStats
