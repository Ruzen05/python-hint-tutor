# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-07

### Added
- Curated curriculum across 8 core Python topics (`variables_types`, `conditionals`, `loops`, `lists_dicts`, `functions`, `recursion`, `exceptions`, `comprehensions`).
- Static AST safety guard and isolated subprocess evaluator (`python -I`, `shell=False`, configurable timeout).
- 3-tier Socratic Hint Engine (`nudge`, `guided`, `scaffold`) with AST/error-aware deterministic analysis, optional Ollama/Gemini/OpenAI rewriter, and anti-leak solution guardrail.
- Async SQLite persistence (`WAL`, `foreign_keys=ON`, `schema_migrations`, serialized write lock) tracking attempts and per-topic struggle metrics.
- Topic mastery engine computing `struggle_score` and recommending next exercises.
- Typer + Rich CLI (`practice`, `hint`, `submit`, `struggles`, `topics`, `serve`).
- FastAPI dark-mode Interactive Python Hint Tutor web UI and JSON API.
