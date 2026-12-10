"""Runtime settings, read from the environment on every call so tests can override them."""

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# The backend only ever listens on loopback.
HOST = "127.0.0.1"
PORT = 8000
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]


@dataclass(frozen=True)
class Settings:
    db_path: Path
    # A browser installation that has not checked in for this long is stale and
    # its tabs are no longer counted. The extension checks in every ~30s.
    stale_seconds: int


def get_settings() -> Settings:
    return Settings(
        db_path=Path(os.environ.get("BM_DB_PATH", BASE_DIR / "data" / "browser_memory.db")),
        stale_seconds=int(os.environ.get("BM_STALE_SECONDS", "90")),
    )