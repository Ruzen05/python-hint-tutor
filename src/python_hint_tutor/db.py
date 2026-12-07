"""Async SQLite persistence layer with WAL mode, migrations, and serialized write lock."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from python_hint_tutor.models import CORE_TOPICS, TOPIC_LABELS, Exercise, TopicStats

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


class Database:
    """Async SQLite database manager with serialized writes and automatic migrations."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()

    async def __aenter__(self) -> Database:
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    @property
    def conn(self) -> aiosqlite.Connection:
        """Return the active SQLite connection or raise if disconnected."""
        if self._conn is None:
            raise RuntimeError("Database is not connected. Call connect() first.")
        return self._conn

    async def connect(self) -> None:
        """Open SQLite connection, apply PRAGMAs, run migrations, and seed topic rows."""
        if self._conn is not None:
            return

        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row

        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA foreign_keys=ON;")
        await self._conn.execute("PRAGMA busy_timeout=5000;")
        await self._conn.commit()

        await self._apply_migrations()
        await self._ensure_topic_rows()

    async def close(self) -> None:
        """Close the SQLite connection if open."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def _apply_migrations(self) -> None:
        """Apply any unrecorded SQL migration scripts from ``migrations/``."""
        async with self._write_lock:
            await self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
                """
            )
            cursor = await self.conn.execute("SELECT version FROM schema_migrations")
            applied = {row["version"] for row in await cursor.fetchall()}

            for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
                version = sql_file.stem
                if version in applied:
                    continue
                script = sql_file.read_text(encoding="utf-8")
                await self.conn.executescript(script)
                await self.conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (version, utc_now_iso()),
                )
            await self.conn.commit()

    async def _ensure_topic_rows(self) -> None:
        """Ensure each core topic has a baseline row in ``topic_stats``."""
        async with self._write_lock:
            for topic in CORE_TOPICS:
                await self.conn.execute(
                    """
                    INSERT OR IGNORE INTO topic_stats (
                        topic, attempts, failures, hints_used, solved, struggle_score, last_practiced_at
                    ) VALUES (?, 0, 0, 0, 0, 0.0, NULL)
                    """,
                    (topic,),
                )
            await self.conn.commit()

    async def sync_exercises(self, exercises: list[Exercise]) -> None:
        """Upsert built-in curriculum exercises into the ``exercises`` table."""
        async with self._write_lock:
            for ex in exercises:
                await self.conn.execute(
                    """
                    INSERT INTO exercises (
                        id, topic, title, difficulty, prompt, starter_code,
                        concept_notes, tests_code, function_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        topic = excluded.topic,
                        title = excluded.title,
                        difficulty = excluded.difficulty,
                        prompt = excluded.prompt,
                        starter_code = excluded.starter_code,
                        concept_notes = excluded.concept_notes,
                        tests_code = excluded.tests_code,
                        function_name = excluded.function_name
                    """,
                    (
                        ex.id,
                        ex.topic,
                        ex.title,
                        ex.difficulty,
                        ex.prompt,
                        ex.starter_code,
                        ex.concept_notes,
                        ex.tests_code,
                        ex.function_name,
                    ),
                )
            await self.conn.commit()

    async def list_exercises(self, topic: str | None = None) -> list[Exercise]:
        """Return exercises (optionally filtered by topic) annotated with solved status."""
        solved_ids = await self.get_solved_exercise_ids()
        if topic:
            cursor = await self.conn.execute(
                "SELECT * FROM exercises WHERE topic = ? ORDER BY rowid",
                (topic,),
            )
        else:
            cursor = await self.conn.execute("SELECT * FROM exercises ORDER BY rowid")
        rows = await cursor.fetchall()
        return [
            Exercise(
                id=row["id"],
                topic=row["topic"],
                title=row["title"],
                difficulty=row["difficulty"],
                prompt=row["prompt"],
                starter_code=row["starter_code"],
                concept_notes=row["concept_notes"],
                tests_code=row["tests_code"],
                function_name=row["function_name"],
                solved=row["id"] in solved_ids,
            )
            for row in rows
        ]

    async def get_exercise(self, exercise_id: str) -> Exercise | None:
        """Fetch a single exercise by ID."""
        cursor = await self.conn.execute(
            "SELECT * FROM exercises WHERE id = ?",
            (exercise_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        solved_ids = await self.get_solved_exercise_ids()
        return Exercise(
            id=row["id"],
            topic=row["topic"],
            title=row["title"],
            difficulty=row["difficulty"],
            prompt=row["prompt"],
            starter_code=row["starter_code"],
            concept_notes=row["concept_notes"],
            tests_code=row["tests_code"],
            function_name=row["function_name"],
            solved=row["id"] in solved_ids,
        )

    async def get_solved_exercise_ids(self) -> set[str]:
        """Return IDs of exercises with at least one passing attempt."""
        cursor = await self.conn.execute(
            "SELECT DISTINCT exercise_id FROM attempt_logs WHERE passed = 1"
        )
        rows = await cursor.fetchall()
        return {row["exercise_id"] for row in rows}

    async def log_attempt(
        self,
        exercise_id: str,
        topic: str,
        code_submitted: str,
        passed: bool,
        error_type: str | None = None,
        hint_level: int = 0,
        created_at: str | None = None,
    ) -> int:
        """Insert a row into ``attempt_logs`` under the write lock and return its ID."""
        timestamp = created_at or utc_now_iso()
        async with self._write_lock:
            cursor = await self.conn.execute(
                """
                INSERT INTO attempt_logs (
                    exercise_id, topic, code_submitted, passed, error_type, hint_level, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exercise_id,
                    topic,
                    code_submitted,
                    1 if passed else 0,
                    error_type,
                    hint_level,
                    timestamp,
                ),
            )
            await self.conn.commit()
            return int(cursor.lastrowid or 0)

    async def get_topic_stats(self, topic: str) -> TopicStats:
        """Fetch stats for a single topic."""
        cursor = await self.conn.execute(
            "SELECT * FROM topic_stats WHERE topic = ?",
            (topic,),
        )
        row = await cursor.fetchone()
        if row is None:
            return TopicStats(
                topic=topic,
                topic_label=TOPIC_LABELS.get(topic, topic),
            )
        return TopicStats(
            topic=row["topic"],
            topic_label=TOPIC_LABELS.get(row["topic"], row["topic"]),
            attempts=row["attempts"],
            failures=row["failures"],
            hints_used=row["hints_used"],
            solved=row["solved"],
            struggle_score=float(row["struggle_score"]),
            last_practiced_at=row["last_practiced_at"],
        )

    async def list_topic_stats(self) -> list[TopicStats]:
        """Return stats for all topics."""
        cursor = await self.conn.execute("SELECT * FROM topic_stats ORDER BY topic")
        rows = await cursor.fetchall()
        return [
            TopicStats(
                topic=row["topic"],
                topic_label=TOPIC_LABELS.get(row["topic"], row["topic"]),
                attempts=row["attempts"],
                failures=row["failures"],
                hints_used=row["hints_used"],
                solved=row["solved"],
                struggle_score=float(row["struggle_score"]),
                last_practiced_at=row["last_practiced_at"],
            )
            for row in rows
        ]

    async def upsert_topic_stats(self, stats: TopicStats) -> None:
        """Persist updated topic metrics under the serialized write lock."""
        async with self._write_lock:
            await self.conn.execute(
                """
                INSERT INTO topic_stats (
                    topic, attempts, failures, hints_used, solved, struggle_score, last_practiced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    attempts = excluded.attempts,
                    failures = excluded.failures,
                    hints_used = excluded.hints_used,
                    solved = excluded.solved,
                    struggle_score = excluded.struggle_score,
                    last_practiced_at = excluded.last_practiced_at
                """,
                (
                    stats.topic,
                    stats.attempts,
                    stats.failures,
                    stats.hints_used,
                    stats.solved,
                    stats.struggle_score,
                    stats.last_practiced_at,
                ),
            )
            await self.conn.commit()
