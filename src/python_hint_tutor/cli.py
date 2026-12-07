"""Typer + Rich command-line interface for Python Hint Tutor."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from python_hint_tutor.config import Settings
from python_hint_tutor.db import Database
from python_hint_tutor.models import CORE_TOPICS, TOPIC_LABELS, Exercise
from python_hint_tutor.services.curriculum import get_builtin_exercises
from python_hint_tutor.services.evaluator import evaluate_submission
from python_hint_tutor.services.hint_engine import HintEngine
from python_hint_tutor.services.mastery import (
    get_struggle_report,
    recommend_next_exercise,
    record_attempt_and_update_stats,
    record_hint_usage,
)
from python_hint_tutor.web import create_app

app = typer.Typer(
    name="pytutor",
    help="Socratic Python Hint Tutor — practice, progressive hints, and topic mastery tracking.",
    no_args_is_help=True,
)
console = Console()
T = TypeVar("T")


def _run_db_action(action: Callable[[Database, Settings], Coroutine[Any, Any, T]]) -> T:
    """Execute an async DB operation cleanly with automatic migrations and exercise seeding."""
    settings = Settings.from_env()

    async def _runner() -> T:
        async with Database(settings.db_path) as db:
            await db.sync_exercises(get_builtin_exercises())
            return await action(db, settings)

    return asyncio.run(_runner())


def _print_exercise_card(exercise: Exercise) -> None:
    status_tag = "[green]SOLVED[/green]" if exercise.solved else "[yellow]UNSOLVED[/yellow]"
    console.print(
        Panel(
            f"[bold cyan]{exercise.title}[/bold cyan]  ({exercise.id})  {status_tag}\n"
            f"[dim]Topic: {TOPIC_LABELS.get(exercise.topic, exercise.topic)} · "
            f"Difficulty: {exercise.difficulty}[/dim]\n\n"
            f"{exercise.prompt}\n\n"
            f"[bold]Concept Notes:[/bold]\n{exercise.concept_notes}",
            title="Python Exercise",
            border_style="cyan",
        )
    )
    console.print(Syntax(exercise.starter_code, "python", theme="monokai", line_numbers=True))


@app.command()
def topics() -> None:
    """List all 8 core Python topics and their built-in practice exercises."""

    async def _op(db: Database, _settings: Settings) -> list[Exercise]:
        return await db.list_exercises()

    exercises = _run_db_action(_op)
    table = Table(title="Python Hint Tutor Curriculum", show_lines=False)
    table.add_column("Topic", style="cyan", no_wrap=True)
    table.add_column("Exercise ID", style="bold white", no_wrap=True)
    table.add_column("Title", style="white")
    table.add_column("Difficulty", style="magenta", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    for ex in exercises:
        status = "[green]Solved[/green]" if ex.solved else "[dim]Unsolved[/dim]"
        table.add_row(
            TOPIC_LABELS.get(ex.topic, ex.topic),
            ex.id,
            ex.title,
            ex.difficulty,
            status,
        )

    console.print(table)


@app.command()
def practice(
    topic: Annotated[
        str | None,
        typer.Argument(
            help="Optional topic slug (e.g. loops, recursion). Defaults to recommended exercise.",
        ),
    ] = None,
    exercise_id: Annotated[
        str | None,
        typer.Option(
            "--exercise",
            "-e",
            help="Open a specific exercise ID directly.",
        ),
    ] = None,
    write_starter: Annotated[
        Path | None,
        typer.Option(
            "--write-starter",
            "-w",
            help="Write starter code to this file path if it does not already exist.",
        ),
    ] = None,
) -> None:
    """Display a recommended or topic-specific practice exercise."""
    if topic is not None and topic not in CORE_TOPICS:
        console.print(
            f"[red]Unknown topic '{topic}'.[/red] Choose one of: {', '.join(CORE_TOPICS)}"
        )
        raise typer.Exit(code=1)

    async def _op(db: Database, _settings: Settings) -> Exercise | None:
        if exercise_id:
            return await db.get_exercise(exercise_id)
        if topic:
            topic_exercises = await db.list_exercises(topic=topic)
            for ex in topic_exercises:
                if not ex.solved:
                    return ex
            return topic_exercises[0] if topic_exercises else None
        return await recommend_next_exercise(db)

    chosen = _run_db_action(_op)
    if chosen is None:
        console.print("[red]Exercise not found.[/red]")
        raise typer.Exit(code=1)

    _print_exercise_card(chosen)

    if write_starter is not None:
        if write_starter.exists():
            console.print(f"[yellow]File already exists, skipped writing:[/yellow] {write_starter}")
        else:
            write_starter.parent.mkdir(parents=True, exist_ok=True)
            write_starter.write_text(chosen.starter_code, encoding="utf-8")
            console.print(f"[green]Starter code written to:[/green] {write_starter}")

    target_hint_file = str(write_starter) if write_starter else f"{chosen.id}.py"
    console.print(
        f"\n[dim]Next steps:[/dim] `pytutor submit {chosen.id} {target_hint_file}` "
        f"or `pytutor hint {chosen.id} --code-file {target_hint_file} --level 1`"
    )


@app.command()
def submit(
    exercise_id: Annotated[str, typer.Argument(help="Target exercise ID.")],
    code_file: Annotated[Path, typer.Argument(help="Path to your Python solution file.")],
) -> None:
    """Evaluate a Python file against the exercise test suite and update mastery stats."""
    if not code_file.exists():
        console.print(f"[red]Code file not found:[/red] {code_file}")
        raise typer.Exit(code=1)

    code = code_file.read_text(encoding="utf-8")

    async def _op(db: Database, settings: Settings) -> tuple[Exercise | None, Any, Any]:
        exercise = await db.get_exercise(exercise_id)
        if exercise is None:
            return None, None, None
        evaluation = evaluate_submission(
            exercise=exercise,
            code=code,
            timeout=settings.sandbox_timeout,
        )
        stats = await record_attempt_and_update_stats(
            db=db,
            exercise=exercise,
            code=code,
            evaluation=evaluation,
        )
        return exercise, evaluation, stats

    exercise, evaluation, stats = _run_db_action(_op)
    if exercise is None:
        console.print(f"[red]Unknown exercise ID:[/red] {exercise_id}")
        raise typer.Exit(code=1)

    if evaluation.passed:
        console.print(
            Panel(
                f"[bold green]PASS[/bold green] ({evaluation.duration_ms} ms)\n"
                f"Exercise: [cyan]{exercise.title}[/cyan] ({exercise.id})\n"
                f"Topic Struggle Score: [bold]{stats.struggle_score:.1f}[/bold]",
                title="Submission Result",
                border_style="green",
            )
        )
    else:
        details = f"[bold red]{evaluation.error_type or 'Failed'}[/bold red]: {evaluation.error_message or ''}"
        if evaluation.failed_case:
            details += f"\n[yellow]Failing case:[/yellow] {evaluation.failed_case}"
        details += f"\n[dim]Topic Struggle Score: {stats.struggle_score:.1f}[/dim]"
        details += f"\n\nTry a Socratic hint: [cyan]pytutor hint {exercise.id} --code-file {code_file} --level 1[/cyan]"
        console.print(Panel(details, title="Submission Result", border_style="red"))


@app.command()
def hint(
    exercise_id: Annotated[str, typer.Argument(help="Target exercise ID.")],
    code_file: Annotated[Path, typer.Option("--code-file", "-c", help="Path to your Python file.")],
    level: Annotated[
        int,
        typer.Option(
            "--level",
            "-l",
            min=1,
            max=3,
            help="Hint tier: 1 (nudge), 2 (guided), or 3 (scaffold).",
        ),
    ] = 1,
) -> None:
    """Get a progressive Tier 1-3 Socratic hint without leaking the full solution."""
    if not code_file.exists():
        console.print(f"[red]Code file not found:[/red] {code_file}")
        raise typer.Exit(code=1)

    code = code_file.read_text(encoding="utf-8")

    async def _op(db: Database, settings: Settings) -> tuple[Exercise | None, Any, Any, Any]:
        exercise = await db.get_exercise(exercise_id)
        if exercise is None:
            return None, None, None, None
        evaluation = evaluate_submission(
            exercise=exercise,
            code=code,
            timeout=settings.sandbox_timeout,
        )
        engine = HintEngine(settings)
        hint_res = await engine.generate_hint(
            exercise=exercise,
            code=code,
            evaluation=evaluation,
            level=level,
        )
        stats = await record_hint_usage(
            db=db,
            exercise=exercise,
            code=code,
            hint_level=hint_res.tier,
            error_type=evaluation.error_type,
        )
        return exercise, evaluation, hint_res, stats

    exercise, _evaluation, hint_res, stats = _run_db_action(_op)
    if exercise is None:
        console.print(f"[red]Unknown exercise ID:[/red] {exercise_id}")
        raise typer.Exit(code=1)

    tier_colors = {1: "cyan", 2: "yellow", 3: "magenta"}
    color = tier_colors.get(hint_res.tier, "cyan")

    console.print(
        Panel(
            f"[bold {color}]Tier {hint_res.tier} ({hint_res.tier_name.upper()})[/bold {color}] "
            f"[dim]· source={hint_res.source}[/dim]\n"
            f"[bold]Detected:[/bold] {hint_res.detected_issue}\n\n"
            f"{hint_res.hint_text}\n\n"
            f"[dim]Concept: {hint_res.concept_note}[/dim]\n"
            f"[dim]Updated topic struggle score: {stats.struggle_score:.1f}[/dim]",
            title=f"Socratic Hint — {exercise.title}",
            border_style=color,
        )
    )


@app.command()
def struggles() -> None:
    """Show per-topic attempts, failures, hints used, struggle score, and next recommendation."""

    async def _op(db: Database, _settings: Settings) -> Any:
        return await get_struggle_report(db)

    report = _run_db_action(_op)
    table = Table(title="Topic Mastery & Struggle Report")
    table.add_column("Topic", style="cyan")
    table.add_column("Attempts", justify="right")
    table.add_column("Failures", justify="right", style="red")
    table.add_column("Hints", justify="right", style="yellow")
    table.add_column("Solved", justify="right", style="green")
    table.add_column("Struggle Score", justify="right", style="bold")

    for row in report.topics:
        score_str = f"{row.struggle_score:.1f}"
        if row.struggle_score >= 50:
            score_fmt = f"[red]{score_str}[/red]"
        elif row.struggle_score > 0:
            score_fmt = f"[yellow]{score_str}[/yellow]"
        else:
            score_fmt = f"[green]{score_str}[/green]"
        table.add_row(
            row.topic_label,
            str(row.attempts),
            str(row.failures),
            str(row.hints_used),
            str(row.solved),
            score_fmt,
        )

    console.print(table)
    if report.recommended_exercise:
        rec = report.recommended_exercise
        console.print(
            f"\n[bold cyan]Recommended Next:[/bold cyan] {rec.title} "
            f"([white]{rec.id}[/white] · {TOPIC_LABELS.get(rec.topic, rec.topic)})"
        )


@app.command()
def serve(
    host: Annotated[str | None, typer.Option("--host", help="Bind host.")] = None,
    port: Annotated[int | None, typer.Option("--port", help="Bind port.")] = None,
) -> None:
    """Start the FastAPI dark-mode Interactive Python Hint Tutor web UI."""
    settings = Settings.from_env()
    bind_host = host or settings.host
    bind_port = port or settings.port
    console.print(f"[green]Starting Python Hint Tutor UI at[/green] http://{bind_host}:{bind_port}")
    uvicorn.run(create_app(settings), host=bind_host, port=bind_port)
