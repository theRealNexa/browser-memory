"""Projects: a GitHub repository plus the ordered chain of chatbot accounts that work on it.

The chain is replaced as a whole (PUT .../accounts). One call covers attach, reorder and
detach, and it is atomic, so the order can never be half-updated.
"""

import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas.accounts import AccountOut
from ..schemas.projects import ProjectAccountsSet, ProjectCreate, ProjectOut, ProjectUpdate
from ..timeutil import iso, now_utc

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _account_out(row: sqlite3.Row) -> AccountOut:
    return AccountOut(
        id=row["id"],
        provider=row["provider"],
        email=row["email"],
        display_name=row["display_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _accounts_by_project(
    db: sqlite3.Connection, project_id: str | None = None
) -> dict[str, list[AccountOut]]:
    sql = (
        "SELECT pa.project_id AS project_id, a.* FROM project_accounts pa"
        " JOIN platform_accounts a ON a.id = pa.account_id"
    )
    params: tuple = ()
    if project_id is not None:
        sql += " WHERE pa.project_id = ?"
        params = (project_id,)
    sql += " ORDER BY pa.project_id, pa.position, a.id"
    grouped: dict[str, list[AccountOut]] = {}
    for row in db.execute(sql, params):
        grouped.setdefault(row["project_id"], []).append(_account_out(row))
    return grouped


def _out(row: sqlite3.Row, accounts: list[AccountOut]) -> ProjectOut:
    return ProjectOut(
        id=row["id"],
        name=row["name"],
        github_owner=row["github_owner"],
        github_repo=row["github_repo"],
        default_branch=row["default_branch"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        accounts=accounts,
    )


def _get_or_404(db: sqlite3.Connection, project_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return row


def _full(db: sqlite3.Connection, project_id: str) -> ProjectOut:
    row = _get_or_404(db, project_id)
    return _out(row, _accounts_by_project(db, project_id).get(project_id, []))


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, db: sqlite3.Connection = Depends(get_db)):
    now = iso(now_utc())
    project_id = f"proj_{uuid.uuid4()}"  # generated here, never by the browser UI
    try:
        db.execute(
            "INSERT INTO projects"
            " (id, name, github_owner, github_repo, default_branch, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                body.name,
                body.github_owner,
                body.github_repo,
                body.default_branch,
                now,
                now,
            ),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="This repository is already registered as a project."
        )
    return _full(db, project_id)


@router.get("", response_model=list[ProjectOut])
def list_projects(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM projects ORDER BY created_at, id").fetchall()
    grouped = _accounts_by_project(db)
    return [_out(r, grouped.get(r["id"], [])) for r in rows]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: sqlite3.Connection = Depends(get_db)):
    return _full(db, project_id)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str, body: ProjectUpdate, db: sqlite3.Connection = Depends(get_db)
):
    row = _get_or_404(db, project_id)
    name = body.name if body.name is not None else row["name"]
    branch = body.default_branch if body.default_branch is not None else row["default_branch"]
    db.execute(
        "UPDATE projects SET name = ?, default_branch = ?, updated_at = ? WHERE id = ?",
        (name, branch, iso(now_utc()), project_id),
    )
    db.commit()
    return _full(db, project_id)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str, db: sqlite3.Connection = Depends(get_db)):
    _get_or_404(db, project_id)
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    db.commit()


@router.put("/{project_id}/accounts", response_model=ProjectOut)
def set_project_accounts(
    project_id: str, body: ProjectAccountsSet, db: sqlite3.Connection = Depends(get_db)
):
    _get_or_404(db, project_id)
    ids = body.account_ids
    if ids:
        placeholders = ",".join("?" * len(ids))
        found = {
            r["id"]
            for r in db.execute(
                f"SELECT id FROM platform_accounts WHERE id IN ({placeholders})", ids
            )
        }
        missing = [i for i in ids if i not in found]
        if missing:
            raise HTTPException(status_code=422, detail=f"Unknown account IDs: {', '.join(missing)}")
    try:
        db.execute("DELETE FROM project_accounts WHERE project_id = ?", (project_id,))
        db.executemany(
            "INSERT INTO project_accounts (project_id, account_id, position) VALUES (?, ?, ?)",
            [(project_id, account_id, position) for position, account_id in enumerate(ids)],
        )
        db.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?", (iso(now_utc()), project_id)
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="An account was removed while saving. Reload and try again.",
        )
    return _full(db, project_id)