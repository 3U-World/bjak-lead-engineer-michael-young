"""Environment variables. Names here must appear in .env.example."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ENV_NAMES = (
    "ASSISTANT_MODE",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "OPENAI_TIMEOUT_SECONDS",
)


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE pairs. Existing environment variables win. Never logs values."""
    env_path = path or (ROOT / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def mode() -> str:
    load_dotenv()
    return os.environ.get("ASSISTANT_MODE", "extractive").strip().lower() or "extractive"


def openai_settings() -> dict:
    load_dotenv()
    timeout_raw = os.environ.get("OPENAI_TIMEOUT_SECONDS", "20").strip() or "20"
    try:
        timeout = float(timeout_raw)
    except ValueError:
        timeout = 20.0
    return {
        "api_key": os.environ.get("OPENAI_API_KEY", "").strip(),
        "base_url": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip(),
        "timeout": timeout,
    }
