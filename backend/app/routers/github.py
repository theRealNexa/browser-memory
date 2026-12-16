"""GitHub connectivity check for a registered project.

Lets you confirm that GITHUB_TOKEN works for a project's repository before the handoff
features depend on it. GitHub failures propagate as GitHubError and are turned into clear
responses by the handler in main.py.
"""

import sqlite3
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas.github import GitHubStatus
from ..services.github import GitHubClient, get_github_factory

router = APIRouter(prefix="/api/projects", tags=["github"])


@router.get("/{project_id}/github/status", response_model=GitHubStatus)
def github_status(
    project_id: str,
    db: sqlite3.Connection = Depends(get_db),
    factory: Callable[[str, str], GitHubClient] = Depends(get_github_factory),
):
    row = db.execute(
        "SELECT github_owner, github_repo FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    with factory(row["github_owner"], row["github_repo"]) as github:
        info = github.get_repo()
        return GitHubStatus(
            full_name=info.full_name,
            default_branch=info.default_branch,
            private=info.private,
            token_configured=github.authenticated,
        )