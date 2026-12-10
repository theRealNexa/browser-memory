"""SQLite access. One short-lived connection per request."""

import sqlite3
from collections.abc import Iterator

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS browser_installations (
    id                 TEXT PRIMARY KEY,
    label              TEXT,
    created_at         TEXT NOT NULL,
    last_seen_at       TEXT NOT NULL,
    extension_version  TEXT
);

CREATE TABLE IF NOT EXISTS platform_accounts (
    id                TEXT PRIMARY KEY,
    provider          TEXT NOT NULL CHECK (provider IN ('chatgpt', 'claude')),
    email             TEXT NOT NULL,
    email_normalized  TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (provider, email_normalized)
);

CREATE TABLE IF NOT EXISTS tab_presence (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    browser_installation_id  TEXT NOT NULL
        REFERENCES browser_installations (id) ON DELETE CASCADE,
    tab_key                  TEXT NOT NULL,
    provider                 TEXT NOT NULL CHECK (provider IN ('chatgpt', 'claude')),
    url                      TEXT NOT NULL,
    page_type                TEXT,
    last_seen_at             TEXT NOT NULL,
    UNIQUE (browser_installation_id, tab_key)
);
"""

_initialized: set[str] = set()


def connect() -> sqlite3.Connection:
    path = get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) not in _initialized:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        _initialized.add(str(path))
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()