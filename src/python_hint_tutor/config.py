"""Runtime configuration loaded from environment variables and ``.env`` files."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_LLM_MODELS: dict[str, str] = {
    "none": "",
    "ollama": "llama3.2",
    "gemini": "gemini-2.0-flash",
    "openai": "gpt-4o-mini",
}

DEFAULT_LLM_BASE_URLS: dict[str, str] = {
    "none": "",
    "ollama": "http://localhost:11434",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "openai": "https://api.openai.com/v1",
}


@dataclass(slots=True)
class Settings:
    """Application settings for database, sandbox evaluator, LLM rewriter, and web server."""

    db_path: Path
    llm_provider: str = "none"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout: float = 15.0
    sandbox_timeout: float = 3.0
    host: str = "127.0.0.1"
    port: int = 8000

    @classmethod
    def from_env(cls, env_file: str | Path | None = None) -> Settings:
        """Load settings from environment variables (and optional ``.env`` file)."""
        load_dotenv(dotenv_path=env_file, override=False)

        raw_db = os.getenv("PYTUTOR_DB_PATH", "").strip()
        db_path = (
            Path(raw_db).expanduser() if raw_db else Path.home() / ".python_hint_tutor" / "tutor.db"
        )

        provider = os.getenv("PYTUTOR_LLM_PROVIDER", "none").strip().lower() or "none"
        if provider not in DEFAULT_LLM_MODELS:
            provider = "none"

        model = os.getenv("PYTUTOR_LLM_MODEL", "").strip() or DEFAULT_LLM_MODELS[provider]
        base_url = os.getenv("PYTUTOR_LLM_BASE_URL", "").strip() or DEFAULT_LLM_BASE_URLS[provider]

        api_key = os.getenv("PYTUTOR_LLM_API_KEY", "").strip()
        if not api_key and provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
        elif not api_key and provider == "gemini":
            api_key = os.getenv("GEMINI_API_KEY", "").strip()

        return cls(
            db_path=db_path,
            llm_provider=provider,
            llm_model=model,
            llm_api_key=api_key,
            llm_base_url=base_url.rstrip("/"),
            llm_timeout=float(os.getenv("PYTUTOR_LLM_TIMEOUT", "15.0")),
            sandbox_timeout=float(os.getenv("PYTUTOR_SANDBOX_TIMEOUT", "3.0")),
            host=os.getenv("PYTUTOR_HOST", "127.0.0.1"),
            port=int(os.getenv("PYTUTOR_PORT", "8000")),
        )
