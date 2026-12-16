import re
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from .accounts import AccountOut

_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,255}$")

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Owner = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=39)]
Repo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Branch = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


def _check_owner(value: str) -> str:
    if not _OWNER.fullmatch(value):
        raise ValueError("must be a valid GitHub username or organization name")
    return value


def _check_repo(value: str) -> str:
    if value in (".", "..") or not _REPO.fullmatch(value):
        raise ValueError("must be a valid GitHub repository name")
    return value


def _check_branch(value: str) -> str:
    bad = (
        not _BRANCH.fullmatch(value)
        or value.startswith(("-", "/"))
        or value.endswith(("/", ".lock"))
        or ".." in value
        or "//" in value
    )
    if bad:
        raise ValueError("must be a valid git branch name")
    return value


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProjectName
    github_owner: Owner
    github_repo: Repo
    default_branch: Branch = "main"

    _owner = field_validator("github_owner")(_check_owner)
    _repo = field_validator("github_repo")(_check_repo)
    _branch = field_validator("default_branch")(_check_branch)


class ProjectUpdate(BaseModel):
    """Only the name and default branch can be edited; the repository is fixed."""

    model_config = ConfigDict(extra="forbid")

    name: ProjectName | None = None
    default_branch: Branch | None = None

    @field_validator("default_branch")
    @classmethod
    def _branch(cls, value):
        return None if value is None else _check_branch(value)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.name is None and self.default_branch is None:
            raise ValueError("Provide a name or a default_branch to update.")
        return self


class ProjectAccountsSet(BaseModel):
    """The full ordered chain of accounts for a project. An empty list clears it."""

    model_config = ConfigDict(extra="forbid")

    account_ids: list[Annotated[str, StringConstraints(min_length=1, max_length=100)]] = Field(
        max_length=20
    )

    @field_validator("account_ids")
    @classmethod
    def _no_duplicates(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("account_ids must not contain duplicates")
        return value


class ProjectOut(BaseModel):
    id: str
    name: str
    github_owner: str
    github_repo: str
    default_branch: str
    created_at: str
    updated_at: str
    accounts: list[AccountOut]