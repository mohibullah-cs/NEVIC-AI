"""Settings, loaded from environment variables and the project's .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "openai/gpt-oss-120b"


def _int(name: str, default: int, low: int, high: int) -> int:
    """Read an integer setting, falling back to the default and clamping."""
    try:
        value = int(os.getenv(name, "").strip() or default)
    except ValueError:
        value = default
    return max(low, min(high, value))


@dataclass(frozen=True)
class Settings:
    # repr=False keeps keys out of logs and tracebacks.
    groq_api_key: str = field(default="", repr=False)
    tavily_api_key: str = field(default="", repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = "https://api.groq.com/openai/v1"
    search_provider: str = "auto"
    host: str = "127.0.0.1"
    port: int = 5000
    max_tool_steps: int = 6
    max_history_chars: int = 12000
    data_dir: Path = BASE_DIR / "data"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "nevic.db"

    @property
    def has_api_key(self) -> bool:
        return bool(self.groq_api_key) and self.groq_api_key != "your_groq_api_key_here"


def load_settings() -> Settings:
    # "utf-8-sig" copes with the byte-order mark Windows Notepad can add.
    load_dotenv(BASE_DIR / ".env", encoding="utf-8-sig")
    env = lambda name, default="": os.getenv(name, "").strip() or default
    data_dir = Path(env("NEVIC_DATA_DIR", str(BASE_DIR / "data")))
    return Settings(
        groq_api_key=env("GROQ_API_KEY"),
        tavily_api_key=env("TAVILY_API_KEY"),
        model=env("GROQ_MODEL", DEFAULT_MODEL),
        base_url=env("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        search_provider=env("SEARCH_PROVIDER", "auto").lower(),
        port=_int("NEVIC_PORT", 5000, 1, 65535),
        max_tool_steps=_int("NEVIC_MAX_TOOL_STEPS", 6, 1, 12),
        max_history_chars=_int("NEVIC_MAX_HISTORY_CHARS", 12000, 1000, 200000),
        data_dir=data_dir,
    )
