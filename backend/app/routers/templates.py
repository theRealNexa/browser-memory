"""Repo state-file templates for a project.

Read-only: the files are returned for the owner to commit. Nothing is written to GitHub.
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas.templates import TemplateFile, TemplatesOut
from ..services.templates import render_state_files

router = APIRouter(prefix="/api/projects", tags=["templates"])


@router.get("/{project_id}/templates", response_model=TemplatesOut)
def get_templates(project_id: str, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute(
        "SELECT name, github_owner, github_repo, default_branch FROM projects WHERE id = ?",
        (project_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    files = render_state_files(
        project_name=row["name"],
        repo=f"{row['github_owner']}/{row['github_repo']}",
        default_branch=row["default_branch"],
    )
    return TemplatesOut(
        files=[TemplateFile(path=f.path, purpose=f.purpose, content=f.content) for f in files]
    )