"""Tab presence reporting.

Each extension installation (one per Chrome profile) PUTs a full snapshot of its own
supported tabs whenever they change, and again every ~30s as a heartbeat. A snapshot
replaces that installation's tabs, so closed tabs and closed windows disappear.
"""

import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..db import get_db
from ..schemas.tabs import (
    Heartbeat,
    InstallationOut,
    Snapshot,
    SnapshotAck,
    TabSummary,
)
from ..services import aggregation
from ..timeutil import iso, now_utc

router = APIRouter(prefix="/api", tags=["tabs"])


@router.put("/installations/{installation_id}/snapshot", response_model=SnapshotAck)
def put_snapshot(
    installation_id: uuid.UUID, body: Snapshot, db: sqlite3.Connection = Depends(get_db)
):
    iid = str(installation_id)
    now = iso(now_utc())

    with db:  # one transaction: commit on success, roll back on error
        db.execute(
            "INSERT INTO browser_installations"
            " (id, label, created_at, last_seen_at, extension_version)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET"
            "   last_seen_at = excluded.last_seen_at,"
            "   extension_version = COALESCE(excluded.extension_version, extension_version),"
            "   label = COALESCE(excluded.label, label)",
            (iid, body.label, now, now, body.extension_version),
        )

        keys = [t.tab_key for t in body.tabs]
        if keys:
            marks = ",".join("?" * len(keys))
            db.execute(
                "DELETE FROM tab_presence"
                f" WHERE browser_installation_id = ? AND tab_key NOT IN ({marks})",
                [iid, *keys],
            )
        else:
            db.execute("DELETE FROM tab_presence WHERE browser_installation_id = ?", (iid,))

        db.executemany(
            "INSERT INTO tab_presence"
            " (browser_installation_id, tab_key, provider, url, page_type, last_seen_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(browser_installation_id, tab_key) DO UPDATE SET"
            "   provider = excluded.provider, url = excluded.url,"
            "   page_type = excluded.page_type, last_seen_at = excluded.last_seen_at",
            [(iid, t.tab_key, t.provider, t.url, t.page_type, now) for t in body.tabs],
        )

        aggregation.prune_old_tabs(db)

    return SnapshotAck(installation_id=iid, tab_count=len(body.tabs), received_at=now)


@router.post("/installations/{installation_id}/heartbeat", status_code=204)
def heartbeat(
    installation_id: uuid.UUID,
    body: Heartbeat | None = None,
    db: sqlite3.Connection = Depends(get_db),
):
    version = body.extension_version if body else None
    with db:
        cur = db.execute(
            "UPDATE browser_installations"
            " SET last_seen_at = ?, extension_version = COALESCE(?, extension_version)"
            " WHERE id = ?",
            (iso(now_utc()), version, str(installation_id)),
        )
    if cur.rowcount == 0:
        raise HTTPException(
            status_code=404, detail="Unknown installation. Send a snapshot first."
        )


@router.get("/tabs/summary", response_model=TabSummary)
def tab_summary(db: sqlite3.Connection = Depends(get_db)):
    return aggregation.summarize(db, get_settings().stale_seconds)


@router.get("/installations", response_model=list[InstallationOut])
def installations(db: sqlite3.Connection = Depends(get_db)):
    return aggregation.list_installations(db, get_settings().stale_seconds)