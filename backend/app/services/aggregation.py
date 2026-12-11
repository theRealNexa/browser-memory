"""Machine-wide tab aggregation.

A browser installation counts as *reporting* if it checked in (snapshot or heartbeat)
within `stale_seconds`. Tabs from stale installations are ignored, so a closed
Chrome profile does not leave phantom tabs behind. Counts are tabs, not unique accounts.
"""

import sqlite3
from datetime import datetime, timedelta

from ..timeutil import iso, now_utc

# Tab rows from installations silent for this long are deleted outright.
PRUNE_AFTER_SECONDS = 24 * 60 * 60


def _cutoff(now: datetime, seconds: int) -> str:
    return iso(now - timedelta(seconds=seconds))


def summarize(db: sqlite3.Connection, stale_seconds: int, now: datetime | None = None) -> dict:
    now = now or now_utc()
    cutoff = _cutoff(now, stale_seconds)

    counts = {"chatgpt": 0, "claude": 0}
    rows = db.execute(
        "SELECT t.provider AS provider, COUNT(*) AS n"
        " FROM tab_presence t"
        " JOIN browser_installations b ON b.id = t.browser_installation_id"
        " WHERE b.last_seen_at >= ?"
        " GROUP BY t.provider",
        (cutoff,),
    ).fetchall()
    for row in rows:
        counts[row["provider"]] = row["n"]

    reporting = db.execute(
        "SELECT COUNT(*) FROM browser_installations WHERE last_seen_at >= ?", (cutoff,)
    ).fetchone()[0]
    last_report = db.execute("SELECT MAX(last_seen_at) FROM browser_installations").fetchone()[0]

    return {
        "total": counts["chatgpt"] + counts["claude"],
        "chatgpt": counts["chatgpt"],
        "claude": counts["claude"],
        "reporting_installations": reporting,
        "stale_after_seconds": stale_seconds,
        "last_report_at": last_report,
        "generated_at": iso(now),
    }


def list_installations(
    db: sqlite3.Connection, stale_seconds: int, now: datetime | None = None
) -> list[dict]:
    now = now or now_utc()
    cutoff = _cutoff(now, stale_seconds)
    rows = db.execute(
        "SELECT b.*, (SELECT COUNT(*) FROM tab_presence t"
        "             WHERE t.browser_installation_id = b.id) AS tab_count"
        " FROM browser_installations b ORDER BY b.created_at, b.id"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "label": r["label"],
            "extension_version": r["extension_version"],
            "created_at": r["created_at"],
            "last_seen_at": r["last_seen_at"],
            "reporting": r["last_seen_at"] >= cutoff,
            "tab_count": r["tab_count"] if r["last_seen_at"] >= cutoff else 0,
        }
        for r in rows
    ]


def prune_old_tabs(db: sqlite3.Connection, now: datetime | None = None) -> None:
    now = now or now_utc()
    db.execute(
        "DELETE FROM tab_presence WHERE browser_installation_id IN"
        " (SELECT id FROM browser_installations WHERE last_seen_at < ?)",
        (_cutoff(now, PRUNE_AFTER_SECONDS),),
    )