"""SQLite access. One short-lived connection per request.

Schema changes: new tables are added with CREATE TABLE IF NOT EXISTS in SCHEMA.
Changing the constraints of an existing table needs a rebuild (SQLite cannot alter
a CHECK), which _migrate() does before SCHEMA runs.
"""

import sqlite3
from collections.abc import Iterator

from .config import get_settings

SCHEMA_VERSION = 2

PROVIDERS = ("chatgpt", "claude", "gemini")
_PROVIDER_CHECK = ", ".join(f"'{p}'" for p in PROVIDERS)

PLATFORM_ACCOUNT_COLUMNS = (
    "id",
    "provider",
    "email",
    "email_normalized",
    "display_name",
    "created_at",
    "updated_at",
)
TAB_PRESENCE_COLUMNS = (
    "id",
    "browser_installation_id",
    "tab_key",
    "provider",
    "url",
    "page_type",
    "last_seen_at",
)


def _platform_accounts_ddl(name: str, guard: str = "") -> str:
    return f"""
CREATE TABLE {guard}{name} (
    id                TEXT PRIMARY KEY,
    provider          TEXT NOT NULL CHECK (provider IN ({_PROVIDER_CHECK})),
    email             TEXT NOT NULL,
    email_normalized  TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (provider, email_normalized)
)"""


def _tab_presence_ddl(name: str, guard: str = "") -> str:
    return f"""
CREATE TABLE {guard}{name} (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    browser_installation_id  TEXT NOT NULL
        REFERENCES browser_installations (id) ON DELETE CASCADE,
    tab_key                  TEXT NOT NULL,
    provider                 TEXT NOT NULL CHECK (provider IN ({_PROVIDER_CHECK})),
    url                      TEXT NOT NULL,
    page_type                TEXT,
    last_seen_at             TEXT NOT NULL,
    UNIQUE (browser_installation_id, tab_key)
)"""


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS browser_installations (
    id                 TEXT PRIMARY KEY,
    label              TEXT,
    created_at         TEXT NOT NULL,
    last_seen_at       TEXT NOT NULL,
    extension_version  TEXT
);

{_platform_accounts_ddl("platform_accounts", "IF NOT EXISTS ")};

{_tab_presence_ddl("tab_presence", "IF NOT EXISTS ")};

-- GitHub names are case-insensitive, so NOCASE makes the unique repo check match.
CREATE TABLE IF NOT EXISTS projects (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    github_owner    TEXT NOT NULL COLLATE NOCASE,
    github_repo     TEXT NOT NULL COLLATE NOCASE,
    default_branch  TEXT NOT NULL DEFAULT 'main',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (github_owner, github_repo)
);

-- The ordered chain of accounts for a project. Order is rewritten by the API, so
-- position is deliberately not UNIQUE (a swap would collide mid-update).
CREATE TABLE IF NOT EXISTS project_accounts (
    project_id  TEXT NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    account_id  TEXT NOT NULL REFERENCES platform_accounts (id) ON DELETE CASCADE,
    position    INTEGER NOT NULL CHECK (position >= 0),
    PRIMARY KEY (project_id, account_id)
);

CREATE INDEX IF NOT EXISTS idx_project_accounts_account ON project_accounts (account_id);
"""

_REBUILDS = (
    ("platform_accounts", _platform_accounts_ddl, PLATFORM_ACCOUNT_COLUMNS),
    ("tab_presence", _tab_presence_ddl, TAB_PRESENCE_COLUMNS),
)

_initialized: set[str] = set()


def _needs_rebuild(conn: sqlite3.Connection, table: str) -> bool:
    """True when the table exists but its provider CHECK is out of date."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    return row is not None and f"provider IN ({_PROVIDER_CHECK})" not in row["sql"]


def _rebuild(conn: sqlite3.Connection, table: str, ddl, columns: tuple[str, ...]) -> None:
    tmp = f"{table}__new"
    cols = ", ".join(columns)
    try:
        conn.executescript(
            f"BEGIN;\nDROP TABLE IF EXISTS {tmp};\n{ddl(tmp)};\n"
            f"INSERT INTO {tmp} ({cols}) SELECT {cols} FROM {table};\n"
            f"DROP TABLE {table};\nALTER TABLE {tmp} RENAME TO {table};\nCOMMIT;"
        )
    except sqlite3.Error:
        if conn.in_transaction:
            conn.rollback()
        raise


def _migrate(conn: sqlite3.Connection) -> None:
    """Rebuild tables whose provider CHECK predates the current PROVIDERS list.

    Foreign keys are switched off during the rebuild so dropping the old table does
    not cascade into tables that reference it, then re-checked before switching on.
    """
    todo = [r for r in _REBUILDS if _needs_rebuild(conn, r[0])]
    if not todo:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        for table, ddl, columns in todo:
            _rebuild(conn, table, ddl, columns)
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise sqlite3.IntegrityError("Schema migration left broken foreign keys.")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def connect() -> sqlite3.Connection:
    path = get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) not in _initialized:
        conn.execute("PRAGMA journal_mode = WAL")
        _migrate(conn)
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        _initialized.add(str(path))
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()