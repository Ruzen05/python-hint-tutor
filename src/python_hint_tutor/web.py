"""FastAPI application and dark-mode Interactive Python Hint Tutor UI."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from python_hint_tutor import __version__
from python_hint_tutor.config import Settings
from python_hint_tutor.db import Database
from python_hint_tutor.models import (
    Exercise,
    HintRequest,
    HintResponse,
    StruggleReport,
    SubmitRequest,
    SubmitResponse,
)
from python_hint_tutor.services.curriculum import get_builtin_exercises
from python_hint_tutor.services.evaluator import evaluate_submission
from python_hint_tutor.services.hint_engine import HintEngine
from python_hint_tutor.services.mastery import (
    get_struggle_report,
    record_attempt_and_update_stats,
    record_hint_usage,
)

_HTML_UI = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Python Hint Tutor — Socratic Coding Lab</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #121931;
      --panel-2: #17203d;
      --border: #27345e;
      --text: #e6ecf8;
      --muted: #93a3c8;
      --accent: #38bdf8;
      --accent-2: #818cf8;
      --success: #34d399;
      --warn: #fbbf24;
      --danger: #fb7185;
      --mono: "Cascadia Code", "Fira Code", Consolas, monospace;
      --sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: var(--sans);
      background: radial-gradient(circle at top right, #162145 0%, var(--bg) 55%);
      color: var(--text);
      min-height: 100vh;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 14px 24px;
      border-bottom: 1px solid var(--border);
      background: rgba(11, 16, 32, 0.85);
      backdrop-filter: blur(8px);
      position: sticky;
      top: 0;
      z-index: 10;
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; }
    .badge {
      font-size: 0.72rem;
      padding: 3px 8px;
      border-radius: 999px;
      background: rgba(56, 189, 248, 0.14);
      color: var(--accent);
      border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .layout {
      display: grid;
      grid-template-columns: 300px 1fr 340px;
      gap: 16px;
      padding: 18px 24px;
      max-width: 1520px;
      margin: 0 auto;
    }
    @media (max-width: 1120px) {
      .layout { grid-template-columns: 1fr; }
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.25);
    }
    h2, h3 { margin: 0 0 10px 0; font-size: 0.98rem; letter-spacing: 0.01em; }
    .muted { color: var(--muted); font-size: 0.86rem; line-height: 1.45; }
    .exercise-list { display: flex; flex-direction: column; gap: 8px; max-height: 75vh; overflow-y: auto; }
    .ex-item {
      text-align: left;
      width: 100%;
      padding: 10px 12px;
      border-radius: 9px;
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--text);
      cursor: pointer;
      transition: border-color 0.15s, transform 0.1s;
    }
    .ex-item:hover { border-color: var(--accent); }
    .ex-item.active { border-color: var(--accent); background: rgba(56, 189, 248, 0.12); }
    .ex-meta { display: flex; justify-content: space-between; font-size: 0.74rem; color: var(--muted); margin-top: 4px; }
    .solved-dot { color: var(--success); font-weight: 600; }
    textarea.editor {
      width: 100%;
      min-height: 290px;
      background: #080d1a;
      color: #e2e8f0;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      font-family: var(--mono);
      font-size: 0.9rem;
      line-height: 1.5;
      resize: vertical;
      outline: none;
    }
    textarea.editor:focus { border-color: var(--accent); }
    .controls { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; align-items: center; }
    button.btn {
      border: 1px solid var(--border);
      background: var(--panel-2);
      color: var(--text);
      padding: 9px 14px;
      border-radius: 8px;
      font-weight: 600;
      font-size: 0.85rem;
      cursor: pointer;
    }
    button.btn:hover { border-color: var(--accent); }
    button.btn-primary {
      background: linear-gradient(135deg, #0284c7, #4f46e5);
      border-color: transparent;
    }
    button.btn-tier1 { border-color: rgba(56, 189, 248, 0.5); color: var(--accent); }
    button.btn-tier2 { border-color: rgba(251, 191, 36, 0.5); color: var(--warn); }
    button.btn-tier3 { border-color: rgba(129, 140, 248, 0.5); color: var(--accent-2); }
    .output-box {
      margin-top: 14px;
      padding: 12px 14px;
      border-radius: 9px;
      background: #090e1d;
      border: 1px solid var(--border);
      font-size: 0.88rem;
      line-height: 1.5;
      white-space: pre-wrap;
    }
    .output-pass { border-color: rgba(52, 211, 153, 0.6); background: rgba(16, 185, 129, 0.08); }
    .output-fail { border-color: rgba(251, 113, 133, 0.6); background: rgba(244, 63, 94, 0.08); }
    .hint-box { border-color: rgba(251, 191, 36, 0.55); background: rgba(251, 191, 36, 0.06); }
    .stat-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 8px 0;
      border-bottom: 1px solid rgba(39, 52, 94, 0.6);
      font-size: 0.83rem;
    }
    .bar-wrap { width: 100%; height: 6px; background: #0b1020; border-radius: 999px; margin-top: 4px; overflow: hidden; }
    .bar-fill { height: 100%; background: linear-gradient(90deg, var(--success), var(--warn), var(--danger)); }
    select.topic-filter {
      width: 100%;
      margin-bottom: 10px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--panel-2);
      border: 1px solid var(--border);
      color: var(--text);
    }
    code { font-family: var(--mono); font-size: 0.85em; color: #93c5fd; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span>Python Hint Tutor</span>
      <span class="badge">Socratic AST Sandbox</span>
    </div>
    <div id="summary-pill" class="muted">Loading mastery stats...</div>
  </header>

  <main class="layout">
    <section class="card">
      <h2>Curriculum</h2>
      <select id="topic-filter" class="topic-filter">
        <option value="">All 8 Topics</option>
      </select>
      <div id="exercise-list" class="exercise-list"></div>
    </section>

    <section class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <h2 id="ex-title">Select an exercise</h2>
        <span id="ex-badge" class="badge">ready</span>
      </div>
      <p id="ex-prompt" class="muted"></p>
      <details style="margin-bottom:12px;">
        <summary style="cursor:pointer;color:var(--accent);font-size:0.86rem;">Concept Notes</summary>
        <div id="ex-notes" class="output-box" style="margin-top:8px;"></div>
      </details>

      <textarea id="code-editor" class="editor" spellcheck="false"></textarea>

      <div class="controls">
        <button id="btn-submit" class="btn btn-primary">Run &amp; Submit</button>
        <button id="btn-hint-1" class="btn btn-tier1">Hint Tier 1: Nudge</button>
        <button id="btn-hint-2" class="btn btn-tier2">Hint Tier 2: Guided</button>
        <button id="btn-hint-3" class="btn btn-tier3">Hint Tier 3: Scaffold</button>
        <button id="btn-reset" class="btn">Reset Starter</button>
      </div>

      <div id="eval-output" class="output-box" style="display:none;"></div>
      <div id="hint-output" class="output-box hint-box" style="display:none;"></div>
    </section>

    <section class="card">
      <h2>Topic Mastery &amp; Struggles</h2>
      <p class="muted">Struggle score combines failure rate, hints per solve, and recency.</p>
      <div id="recommended-box" class="output-box" style="margin-bottom:12px;"></div>
      <div id="struggle-list"></div>
    </section>
  </main>

  <script>
    let allExercises = [];
    let currentExercise = null;

    const editor = document.getElementById("code-editor");
    editor.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const start = editor.selectionStart;
        const end = editor.selectionEnd;
        editor.value = editor.value.substring(0, start) + "    " + editor.value.substring(end);
        editor.selectionStart = editor.selectionEnd = start + 4;
      }
    });

    async function loadExercises(topic = "") {
      const url = topic ? `/api/exercises?topic=${encodeURIComponent(topic)}` : "/api/exercises";
      const res = await fetch(url);
      allExercises = await res.json();
      renderExerciseList();
      if (!currentExercise && allExercises.length > 0) {
        selectExercise(allExercises[0]);
      }
    }

    function renderExerciseList() {
      const container = document.getElementById("exercise-list");
      container.innerHTML = "";
      for (const ex of allExercises) {
        const btn = document.createElement("button");
        btn.className = "ex-item" + (currentExercise && currentExercise.id === ex.id ? " active" : "");
        btn.innerHTML = `
          <div style="font-weight:600;font-size:0.88rem;">${ex.title}</div>
          <div class="ex-meta">
            <span>${ex.topic} · ${ex.difficulty}</span>
            <span>${ex.solved ? '<span class="solved-dot">Solved</span>' : 'Unsolved'}</span>
          </div>`;
        btn.onclick = () => selectExercise(ex);
        container.appendChild(btn);
      }
    }

    function selectExercise(ex) {
      currentExercise = ex;
      document.getElementById("ex-title").textContent = ex.title;
      document.getElementById("ex-badge").textContent = `${ex.topic} · ${ex.difficulty}`;
      document.getElementById("ex-prompt").textContent = ex.prompt;
      document.getElementById("ex-notes").textContent = ex.concept_notes;
      editor.value = ex.starter_code;
      document.getElementById("eval-output").style.display = "none";
      document.getElementById("hint-output").style.display = "none";
      renderExerciseList();
    }

    async function loadStruggles() {
      const res = await fetch("/api/struggles");
      const data = await res.json();
      document.getElementById("summary-pill").textContent =
        `Solved: ${data.total_solved} · Attempts: ${data.total_attempts}`;

      const recBox = document.getElementById("recommended-box");
      if (data.recommended_exercise) {
        recBox.innerHTML = `<strong>Recommended Next:</strong> ${data.recommended_exercise.title} (<code>${data.recommended_exercise.topic}</code>)`;
      } else {
        recBox.textContent = "All exercises completed!";
      }

      const filterSelect = document.getElementById("topic-filter");
      if (filterSelect.options.length <= 1) {
        for (const t of data.topics) {
          const opt = document.createElement("option");
          opt.value = t.topic;
          opt.textContent = t.topic_label;
          filterSelect.appendChild(opt);
        }
      }

      const list = document.getElementById("struggle-list");
      list.innerHTML = "";
      for (const t of data.topics) {
        const row = document.createElement("div");
        row.className = "stat-row";
        row.innerHTML = `
          <div style="width:100%;">
            <div style="display:flex;justify-content:space-between;">
              <span>${t.topic_label}</span>
              <span><strong>${t.struggle_score.toFixed(1)}</strong></span>
            </div>
            <div class="bar-wrap"><div class="bar-fill" style="width:${Math.min(100, t.struggle_score)}%;"></div></div>
            <div class="muted" style="font-size:0.74rem;margin-top:3px;">
              Attempts: ${t.attempts} · Fails: ${t.failures} · Hints: ${t.hints_used} · Solved: ${t.solved}
            </div>
          </div>`;
        list.appendChild(row);
      }
    }

    async function submitCode() {
      if (!currentExercise) return;
      const out = document.getElementById("eval-output");
      out.style.display = "block";
      out.className = "output-box";
      out.textContent = "Running in isolated AST sandbox...";

      const res = await fetch("/api/submit", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ exercise_id: currentExercise.id, code: editor.value }),
      });
      const data = await res.json();
      const ev = data.evaluation;
      if (ev.passed) {
        out.className = "output-box output-pass";
        out.textContent = `PASS (${ev.duration_ms} ms) — All test cases passed!` + (ev.stdout ? `\nStdout:\n${ev.stdout}` : "");
      } else {
        out.className = "output-box output-fail";
        out.textContent = `${ev.error_type || "Failed"}: ${ev.error_message || ""}` +
          (ev.failed_case ? `\nCase: ${ev.failed_case}` : "") +
          (ev.stdout ? `\nStdout:\n${ev.stdout}` : "");
      }
      await loadExercises(document.getElementById("topic-filter").value);
      await loadStruggles();
    }

    async function requestHint(level) {
      if (!currentExercise) return;
      const box = document.getElementById("hint-output");
      box.style.display = "block";
      box.textContent = `Generating Tier ${level} Socratic hint...`;

      const res = await fetch("/api/hint", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ exercise_id: currentExercise.id, code: editor.value, level }),
      });
      const data = await res.json();
      const h = data.hint;
      box.textContent =
        `[Tier ${h.tier} · ${h.tier_name.toUpperCase()} · ${h.source}]\n` +
        `Detected: ${h.detected_issue}\n\n` +
        `${h.hint_text}\n\n` +
        `Concept: ${h.concept_note}`;
      await loadStruggles();
    }

    document.getElementById("btn-submit").onclick = submitCode;
    document.getElementById("btn-hint-1").onclick = () => requestHint(1);
    document.getElementById("btn-hint-2").onclick = () => requestHint(2);
    document.getElementById("btn-hint-3").onclick = () => requestHint(3);
    document.getElementById("btn-reset").onclick = () => {
      if (currentExercise) editor.value = currentExercise.starter_code;
    };
    document.getElementById("topic-filter").onchange = (e) => loadExercises(e.target.value);

    loadExercises();
    loadStruggles();
  </script>
</body>
</html>
"""


def create_app(
    settings: Settings | None = None,
    db: Database | None = None,
    hint_engine: HintEngine | None = None,
) -> FastAPI:
    """Construct and configure the FastAPI application."""
    resolved_settings = settings or Settings.from_env()
    owns_db = db is None
    database = db or Database(resolved_settings.db_path)
    engine = hint_engine or HintEngine(resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await database.connect()
        await database.sync_exercises(get_builtin_exercises())
        try:
            yield
        finally:
            if owns_db:
                await database.close()

    fastapi_app = FastAPI(
        title="Python Hint Tutor",
        version=__version__,
        description="Socratic Python Hint Tutor with AST safety sandbox and topic mastery tracking.",
        lifespan=lifespan,
    )

    @fastapi_app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse(content=_HTML_UI)

    @fastapi_app.get("/health")
    async def health() -> dict[str, object]:
        exercises = await database.list_exercises()
        return {
            "status": "ok",
            "version": __version__,
            "exercises_loaded": len(exercises),
        }

    @fastapi_app.get("/api/exercises", response_model=list[Exercise])
    async def list_exercises(
        topic: str | None = Query(default=None, description="Optional topic filter"),
    ) -> list[Exercise]:
        return await database.list_exercises(topic=topic or None)

    @fastapi_app.post("/api/submit", response_model=SubmitResponse)
    async def submit_solution(payload: SubmitRequest) -> SubmitResponse:
        exercise = await database.get_exercise(payload.exercise_id)
        if exercise is None:
            raise HTTPException(
                status_code=404, detail=f"Exercise '{payload.exercise_id}' not found"
            )

        evaluation = evaluate_submission(
            exercise=exercise,
            code=payload.code,
            timeout=resolved_settings.sandbox_timeout,
        )
        updated_stats = await record_attempt_and_update_stats(
            db=database,
            exercise=exercise,
            code=payload.code,
            evaluation=evaluation,
        )
        return SubmitResponse(
            exercise_id=exercise.id,
            topic=exercise.topic,
            evaluation=evaluation,
            topic_stats=updated_stats,
        )

    @fastapi_app.post("/api/hint", response_model=HintResponse)
    async def get_hint(payload: HintRequest) -> HintResponse:
        exercise = await database.get_exercise(payload.exercise_id)
        if exercise is None:
            raise HTTPException(
                status_code=404, detail=f"Exercise '{payload.exercise_id}' not found"
            )

        evaluation = evaluate_submission(
            exercise=exercise,
            code=payload.code,
            timeout=resolved_settings.sandbox_timeout,
        )
        hint = await engine.generate_hint(
            exercise=exercise,
            code=payload.code,
            evaluation=evaluation,
            level=payload.level,
        )
        updated_stats = await record_hint_usage(
            db=database,
            exercise=exercise,
            code=payload.code,
            hint_level=hint.tier,
            error_type=evaluation.error_type,
        )
        return HintResponse(
            hint=hint,
            evaluation=evaluation,
            topic_stats=updated_stats,
        )

    @fastapi_app.get("/api/struggles", response_model=StruggleReport)
    async def struggles() -> StruggleReport:
        return await get_struggle_report(database)

    return fastapi_app


app = create_app()
