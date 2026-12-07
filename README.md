# Python Hint Tutor

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](.github/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)

A Socratic Python practice tutor featuring a static AST safety guard, isolated subprocess test execution, a **3-tier progressive hint engine** (`nudge` → `guided` → `scaffold`) with anti-leak solution guardrails, and async SQLite topic mastery tracking across 8 core Python topics.

## Architecture

```mermaid
flowchart LR
    Learner["Learner (CLI / Dark-Mode Web UI)"] -->|"Submit or Request Hint"| Sandbox["AST Safety Guard + Subprocess Sandbox (python -I)"]
    Sandbox -->|"Pass / Error / Failed Case"| HintEngine["Socratic Hint Engine (Tier 1-3 + Anti-Leak Guardrail)"]
    HintEngine -->|"Optional Rewrite (Ollama / Gemini / OpenAI)"| HintOut["Progressive Hint Output"]
    Sandbox -->|"Attempt Outcome"| Mastery["Topic Mastery Service"]
    HintEngine -->|"Hint Tier Usage"| Mastery
    Mastery -->|"WAL + Serialized Write Lock"| SQLite[("SQLite (exercises, attempt_logs, topic_stats)")]
    SQLite -->|"Weakest Topics & Next Exercise"| Learner
```

## Core Features

- **Curated 8-Topic Curriculum** (`variables_types`, `conditionals`, `loops`, `lists_dicts`, `functions`, `recursion`, `exceptions`, `comprehensions`): 16 practice problems with starter code, progressive concept notes, and deterministic `assert` test suites.
- **AST Safety Guard + Isolated Runner**: Rejects unsafe imports (`os`, `subprocess`, `socket`, `sys`, `importlib`, etc.), dynamic calls (`eval`, `exec`, `open`, `__import__`), and dunder attribute escapes before running learner code inside `subprocess.run([sys.executable, "-I", ...], shell=False, timeout=3.0)`.
- **3-Tier Socratic Hint Engine**:
  - **Tier 1 (`nudge`)**: Conceptual question pointing at the failing area without leaking code.
  - **Tier 2 (`guided`)**: Pinpoints the exact line, AST bug pattern (e.g., `print` instead of `return`, early `return` inside a loop, list mutation while iterating, missing recursion base case, off-by-one `range`), or runtime error + explains the Python concept.
  - **Tier 3 (`scaffold`)**: Structured pseudocode / fill-in-the-blank skeleton (`___`) that still avoids handing over a copy-paste solution.
  - **Optional LLM Rewriter + Guardrail**: Supports Ollama, Gemini, and OpenAI-compatible endpoints via `httpx`, automatically strips leaked full implementations (`guardrail_triggered`), and falls back cleanly to deterministic AST heuristics when offline.
- **Async SQLite Mastery Tracking**: Uses `aiosqlite` with `WAL` mode, `foreign_keys=ON`, `schema_migrations`, and an `asyncio.Lock` for serialized writes. Tracks attempts, failures, hints used, solved exercises, and computes per-topic `struggle_score` (failure ratio + hints-per-solve + recency).

## Quick Start

```bash
uv sync --python 3.12
uv run pytutor topics
```

### CLI Commands

```bash
# List all 8 topics and built-in exercises
uv run pytutor topics

# Open a recommended exercise (or target a specific topic) and write starter code
uv run pytutor practice loops --write-starter solution.py

# Submit your solution to the AST-guarded sandbox
uv run pytutor submit loop_sum_multiples solution.py

# Request progressive Socratic hints (Tier 1 = nudge, 2 = guided, 3 = scaffold)
uv run pytutor hint loop_sum_multiples --code-file solution.py --level 1
uv run pytutor hint loop_sum_multiples --code-file solution.py --level 2
uv run pytutor hint loop_sum_multiples --code-file solution.py --level 3

# Inspect per-topic struggle scores and recommended next exercise
uv run pytutor struggles

# Launch the Dark-Mode Web UI (http://127.0.0.1:8000)
uv run pytutor serve
```

You can also run the CLI via `python -m python_hint_tutor`.

### Web UI & REST API

Start the FastAPI server with `uv run pytutor serve` and open `http://127.0.0.1:8000`:

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/` | `GET` | Dark-mode Interactive Python Hint Tutor UI |
| `/api/exercises` | `GET` | List curriculum exercises (optional `?topic=`) |
| `/api/submit` | `POST` | Evaluate submission in sandbox and update mastery |
| `/api/hint` | `POST` | Generate Tier 1–3 Socratic hint and record hint usage |
| `/api/struggles` | `GET` | Per-topic struggle metrics and next exercise recommendation |
| `/health` | `GET` | Service health and loaded exercise count |

### Optional LLM Hint Rewriter

Copy `.env.example` to `.env` and configure `PYTUTOR_LLM_PROVIDER` (`none`, `ollama`, `gemini`, or `openai`), `PYTUTOR_LLM_MODEL`, and `PYTUTOR_LLM_API_KEY` (if required). When `PYTUTOR_LLM_PROVIDER=none` or an endpoint is unreachable, the tutor seamlessly uses its deterministic AST/error-aware analyzer.

### Docker

```bash
docker build -t python-hint-tutor .
docker run --rm -p 8000:8000 -v pytutor_data:/data python-hint-tutor
```

## Development & CI

The CI workflow at [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs formatting, linting, tests, and CLI smoke checks across Python 3.11 and 3.12:

```bash
uv run ruff format --check .
uv run ruff check .
uv run pytest -v
```

## License

MIT © 2026 [Ruzen05](LICENSE)
