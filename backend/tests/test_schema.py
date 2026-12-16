"""Schema tests: provider migration, project tables, and Gemini through the API."""

import sqlite3

import pytest

from app import db

TS = "2026-12-16T00:00:00Z"

# The schema as it was before Gemini and projects existed.
OLD_SCHEMA = """
CREATE TABLE browser_installations (
    id                 TEXT PRIMARY KEY,
    label              TEXT,
    created_at         TEXT NOT NULL,
    last_seen_at       TEXT NOT NULL,
    extension_version  TEXT
);
CREATE TABLE platform_accounts (
    id                TEXT PRIMARY KEY,
    provider          TEXT NOT NULL CHECK (provider IN ('chatgpt', 'claude')),
    email             TEXT NOT NULL,
    email_normalized  TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (provider, email_normalized)
);
CREATE TABLE tab_presence (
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


@pytest.fixture
def fresh_conn(tmp_path, monkeypatch):
    monkeypatch.setenv("BM_DB_PATH", str(tmp_path / "fresh.db"))
    monkeypatch.setattr(db, "_initialized", set())
    conn = db.connect()
    yield conn
    conn.close()


@pytest.fixture
def old_conn(tmp_path, monkeypatch):
    """A connection opened through db.connect() on a database built with the old schema."""
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.executescript(OLD_SCHEMA)
    raw.execute(
        "INSERT INTO browser_installations (id, label, created_at, last_seen_at)"
        " VALUES ('inst1', 'laptop', ?, ?)",
        (TS, TS),
    )
    raw.execute(
        "INSERT INTO platform_accounts"
        " (id, provider, email, email_normalized, display_name, created_at, updated_at)"
        " VALUES ('acct_1', 'claude', 'A@Example.com', 'a@example.com', 'Main', ?, ?)",
        (TS, TS),
    )
    for tab_id, key in ((5, "t5"), (9, "t9")):
        raw.execute(
            "INSERT INTO tab_presence"
            " (id, browser_installation_id, tab_key, provider, url, page_type, last_seen_at)"
            " VALUES (?, 'inst1', ?, 'chatgpt', 'https://chatgpt.com/c/x', 'conversation', ?)",
            (tab_id, key, TS),
        )
    raw.commit()
    raw.close()

    monkeypatch.setenv("BM_DB_PATH", str(path))
    monkeypatch.setattr(db, "_initialized", set())
    conn = db.connect()
    yield conn
    conn.close()


def _tables(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {r["name"] for r in rows}


def _add_account(conn, account_id="acct_a", provider="claude", email="a@example.com"):
    conn.execute(
        "INSERT INTO platform_accounts"
        " (id, provider, email, email_normalized, display_name, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'Name', ?, ?)",
        (account_id, provider, email, email.lower(), TS, TS),
    )


def _add_project(conn, project_id="proj_a", owner="theRealNexa", repo="browser-memory"):
    conn.execute(
        "INSERT INTO projects (id, name, github_owner, github_repo, created_at, updated_at)"
        " VALUES (?, 'P', ?, ?, ?, ?)",
        (project_id, owner, repo, TS, TS),
    )


def _link(conn, project_id="proj_a", account_id="acct_a", position=0):
    conn.execute(
        "INSERT INTO project_accounts (project_id, account_id, position) VALUES (?, ?, ?)",
        (project_id, account_id, position),
    )


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


# --- fresh database -------------------------------------------------------------


def test_fresh_db_has_all_tables_and_version(fresh_conn):
    expected = {
        "browser_installations",
        "platform_accounts",
        "tab_presence",
        "projects",
        "project_accounts",
    }
    assert expected <= _tables(fresh_conn)
    assert fresh_conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION


def test_fresh_db_accepts_gemini(fresh_conn):
    _add_account(fresh_conn, provider="gemini")
    fresh_conn.commit()
    assert _count(fresh_conn, "platform_accounts") == 1


# --- migration of an old database -----------------------------------------------


def test_migration_keeps_existing_rows(old_conn):
    account = old_conn.execute("SELECT * FROM platform_accounts").fetchone()
    assert account["id"] == "acct_1"
    assert account["email"] == "A@Example.com"
    assert account["email_normalized"] == "a@example.com"
    tab_ids = [r["id"] for r in old_conn.execute("SELECT id FROM tab_presence ORDER BY id")]
    assert tab_ids == [5, 9]


def test_migrated_tables_accept_gemini(old_conn):
    _add_account(old_conn, account_id="acct_g", provider="gemini", email="g@example.com")
    old_conn.execute(
        "INSERT INTO tab_presence"
        " (browser_installation_id, tab_key, provider, url, page_type, last_seen_at)"
        " VALUES ('inst1', 'tg', 'gemini', 'https://gemini.google.com/app', 'home', ?)",
        (TS,),
    )
    old_conn.commit()
    assert _count(old_conn, "platform_accounts") == 2
    assert _count(old_conn, "tab_presence") == 3


def test_migrated_tables_still_reject_unknown_provider(old_conn):
    with pytest.raises(sqlite3.IntegrityError):
        _add_account(old_conn, account_id="acct_x", provider="other", email="x@example.com")


def test_migrated_tab_presence_keeps_cascade_from_installation(old_conn):
    old_conn.execute("DELETE FROM browser_installations WHERE id = 'inst1'")
    old_conn.commit()
    assert _count(old_conn, "tab_presence") == 0


def test_migration_creates_project_tables_and_version(old_conn):
    assert {"projects", "project_accounts"} <= _tables(old_conn)
    assert old_conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION


def test_migration_is_idempotent(old_conn):
    assert not db._needs_rebuild(old_conn, "platform_accounts")
    assert not db._needs_rebuild(old_conn, "tab_presence")
    db._migrate(old_conn)
    assert _count(old_conn, "platform_accounts") == 1
    assert _count(old_conn, "tab_presence") == 2


# --- project tables -------------------------------------------------------------


def test_repo_can_only_be_registered_once_ignoring_case(fresh_conn):
    _add_project(fresh_conn, "proj_a", "theRealNexa", "Browser-Memory")
    with pytest.raises(sqlite3.IntegrityError):
        _add_project(fresh_conn, "proj_b", "therealnexa", "browser-memory")


def test_deleting_an_account_removes_its_links_but_not_the_project(fresh_conn):
    _add_account(fresh_conn)
    _add_project(fresh_conn)
    _link(fresh_conn)
    fresh_conn.commit()
    fresh_conn.execute("DELETE FROM platform_accounts WHERE id = 'acct_a'")
    fresh_conn.commit()
    assert _count(fresh_conn, "project_accounts") == 0
    assert _count(fresh_conn, "projects") == 1


def test_deleting_a_project_removes_its_links_but_not_the_account(fresh_conn):
    _add_account(fresh_conn)
    _add_project(fresh_conn)
    _link(fresh_conn)
    fresh_conn.commit()
    fresh_conn.execute("DELETE FROM projects WHERE id = 'proj_a'")
    fresh_conn.commit()
    assert _count(fresh_conn, "project_accounts") == 0
    assert _count(fresh_conn, "platform_accounts") == 1


def test_an_account_can_only_be_linked_once_per_project(fresh_conn):
    _add_account(fresh_conn)
    _add_project(fresh_conn)
    _link(fresh_conn, position=0)
    with pytest.raises(sqlite3.IntegrityError):
        _link(fresh_conn, position=1)


def test_link_position_cannot_be_negative(fresh_conn):
    _add_account(fresh_conn)
    _add_project(fresh_conn)
    with pytest.raises(sqlite3.IntegrityError):
        _link(fresh_conn, position=-1)


def test_link_requires_existing_project_and_account(fresh_conn):
    with pytest.raises(sqlite3.IntegrityError):
        _link(fresh_conn, project_id="nope", account_id="nope")


# --- API ------------------------------------------------------------------------


def test_gemini_account_can_be_registered(client):
    resp = client.post(
        "/api/accounts",
        json={"provider": "gemini", "email": "g@example.com", "display_name": "G"},
    )
    assert resp.status_code == 201
    assert resp.json()["provider"] == "gemini"


def test_duplicate_gemini_account_returns_a_clear_conflict(client):
    body = {"provider": "gemini", "email": "g@example.com", "display_name": "G"}
    assert client.post("/api/accounts", json=body).status_code == 201
    resp = client.post("/api/accounts", json=body)
    assert resp.status_code == 409
    assert "Gemini" in resp.json()["detail"]