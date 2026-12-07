# Contributing to python-hint-tutor

Thank you for your interest in improving `python-hint-tutor`!

## Development Setup

1. Install [uv](https://docs.astral.sh/uv/).
2. Sync dependencies and Python 3.12:
   ```bash
   uv sync --python 3.12
   ```
3. Run quality checks before opening a pull request:
   ```bash
   uv run ruff format .
   uv run ruff check .
   uv run pytest -v
   ```

## Guidelines

- Keep hints Socratic: never reveal complete copy-paste solutions in any hint tier.
- Ensure any new exercises in `services/curriculum.py` include clear starter code, concept notes, and deterministic `assert` test cases.
- Add or update unit tests in `tests/` for all behavioral changes.
