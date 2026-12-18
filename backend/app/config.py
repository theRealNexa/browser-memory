"""Runtime settings, read from the environment on every call so tests can override them."""

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# The backend only ever listens on loopback.
HOST = "127.0.0.1"
PORT = 8000
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

GITHUB_API_URL = "https://api.github.com"


@dataclass(frozen=True)
class Settings:
    db_path: Path
    # A browser installation that has not checked in for this long is stale and
    # its tabs are no longer counted. The extension checks in every ~30s.
    stale_seconds: int
    # Read-only GitHub token from the GITHUB_TOKEN environment variable. Optional: public
    # repositories work without it, at a much lower rate limit. repr=False keeps it out of
    # logs and tracebacks that print the settings object.
    github_token: str | None = field(default=None, repr=False)


def get_settings() -> Settings:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    return Settings(
        db_path=Path(os.environ.get("BM_DB_PATH", BASE_DIR / "data" / "browser_memory.db")),
        stale_seconds=int(os.environ.get("BM_STALE_SECONDS", "90")),
        github_token=token or None,
    )