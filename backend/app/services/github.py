"""Read-only GitHub client.

Used to build handoffs from a repository. It only ever issues GET requests. The token
comes from the GITHUB_TOKEN environment variable (see config.py) and is sent as a bearer
header; it is never stored, logged or included in an error message.

Every failure becomes a GitHubError carrying the HTTP status our own API should return and
a plain-language detail, so routes can let it propagate (main.py turns it into a response).
"""

import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from ..config import GITHUB_API_URL, get_settings
from ..timeutil import iso

API_VERSION = "2022-11-28"
# State files are small text files; anything bigger is not one.
MAX_FILE_BYTES = 200_000
_UNEXPECTED = "GitHub returned an unexpected response."


class GitHubError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class GitHubNotFound(GitHubError):
    """The repository, file, branch or commit does not exist (or is not visible)."""

    def __init__(self, detail: str) -> None:
        super().__init__(404, detail)


@dataclass(frozen=True)
class RepoInfo:
    full_name: str
    default_branch: str
    private: bool


@dataclass(frozen=True)
class RepoFile:
    path: str
    sha: str
    size: int
    text: str


@dataclass(frozen=True)
class Commit:
    sha: str
    message: str  # first line only
    author: str | None
    date: str | None
    url: str | None


@dataclass(frozen=True)
class Issue:
    number: int
    title: str
    labels: tuple[str, ...]
    url: str | None
    updated_at: str | None


@dataclass(frozen=True)
class Branch:
    name: str
    sha: str | None
    protected: bool


def _int_header(resp: httpx.Response, name: str) -> int | None:
    try:
        return int(resp.headers[name])
    except (KeyError, ValueError):
        return None


def _is_rate_limited(resp: httpx.Response) -> bool:
    if resp.status_code == 429:
        return True
    return resp.status_code == 403 and (
        resp.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in resp.headers
    )


def _rate_limit_message(resp: httpx.Response) -> str:
    retry_after = _int_header(resp, "retry-after")
    if retry_after is not None:
        return f"GitHub rate limit reached. Try again in {retry_after} seconds."
    reset = _int_header(resp, "x-ratelimit-reset")
    if reset is not None:
        when = iso(datetime.fromtimestamp(reset, tz=timezone.utc))
        return f"GitHub rate limit reached. It resets at {when}."
    return "GitHub rate limit reached. Try again later."


def _clean_path(path: str) -> str:
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"Invalid repository path: {path!r}")
    return path


def _clean_ref(ref: str) -> str:
    if not ref or any(c.isspace() for c in ref):
        raise ValueError(f"Invalid git ref: {ref!r}")
    return ref


def _utc_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _limit(limit: int) -> int:
    return max(1, min(limit, 100))


def _expect(data: Any, kind: type) -> Any:
    if not isinstance(data, kind):
        raise GitHubError(502, _UNEXPECTED)
    return data


def _commit(item: dict) -> Commit:
    commit = item.get("commit") or {}
    author = commit.get("author") or {}
    message = str(commit.get("message") or "").strip()
    return Commit(
        sha=str(item.get("sha", "")),
        message=message.splitlines()[0] if message else "",
        author=author.get("name"),
        date=author.get("date"),
        url=item.get("html_url"),
    )


class GitHubClient:
    def __init__(
        self,
        owner: str,
        repo: str,
        token: str | None = None,
        *,
        http: httpx.Client | None = None,
        base_url: str = GITHUB_API_URL,
        timeout: float = 10.0,
    ) -> None:
        self._owner = owner
        self._repo = repo
        self._token = token or None
        self._base_url = base_url.rstrip("/")
        self._owns_http = http is None
        self._http = http if http is not None else httpx.Client(timeout=timeout)

    @property
    def authenticated(self) -> bool:
        return self._token is not None

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # --- requests -------------------------------------------------------------

    def _repo_path(self) -> str:
        return f"/repos/{quote(self._owner, safe='')}/{quote(self._repo, safe='')}"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "browser-memory",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _error_for(self, resp: httpx.Response, what: str) -> GitHubError:
        status = resp.status_code
        if _is_rate_limited(resp):
            return GitHubError(429, _rate_limit_message(resp))
        if status == 401:
            return GitHubError(
                502, "GitHub rejected GITHUB_TOKEN. Check that it is valid and has not expired."
            )
        if status == 404:
            reason = (
                "the token cannot see it"
                if self._token
                else "it may be private and GITHUB_TOKEN is not set"
            )
            return GitHubNotFound(f"GitHub could not find {what}. It may not exist, or {reason}.")
        if status == 403:
            return GitHubError(
                502,
                "GitHub refused access (403). The token may lack read permission for this repository.",
            )
        if status >= 500:
            return GitHubError(502, f"GitHub is unavailable (status {status}).")
        return GitHubError(502, f"GitHub returned an unexpected status ({status}).")

    def _get(self, path: str, *, what: str, params: dict | None = None) -> Any:
        url = f"{self._base_url}{path}"
        try:
            resp = self._http.get(url, params=params, headers=self._headers())
        except httpx.TimeoutException:
            raise GitHubError(504, "GitHub did not respond in time.") from None
        except httpx.HTTPError:
            raise GitHubError(502, "Could not reach GitHub.") from None
        if resp.status_code >= 400:
            raise self._error_for(resp, what)
        try:
            return resp.json()
        except ValueError:
            raise GitHubError(502, _UNEXPECTED) from None

    # --- reads ----------------------------------------------------------------

    def get_repo(self) -> RepoInfo:
        data = _expect(self._get(self._repo_path(), what="the repository"), dict)
        return RepoInfo(
            full_name=str(data.get("full_name") or f"{self._owner}/{self._repo}"),
            default_branch=str(data.get("default_branch") or ""),
            private=bool(data.get("private", False)),
        )

    def get_file(self, path: str, ref: str | None = None) -> RepoFile:
        clean = _clean_path(path)
        data = self._get(
            f"{self._repo_path()}/contents/{quote(clean, safe='/')}",
            what=f"the file '{clean}'",
            params={"ref": ref} if ref else None,
        )
        if isinstance(data, list):
            raise GitHubError(422, f"'{clean}' is a directory, not a file.")
        data = _expect(data, dict)
        kind = data.get("type")
        if kind not in (None, "file"):
            raise GitHubError(422, f"'{clean}' is a {kind}, not a regular file.")
        size = int(data.get("size") or 0)
        if size > MAX_FILE_BYTES:
            raise GitHubError(422, f"'{clean}' is too large to read ({size} bytes).")
        if data.get("encoding") != "base64":
            raise GitHubError(502, _UNEXPECTED)
        try:
            text = base64.b64decode(data.get("content") or "").decode("utf-8", errors="replace")
        except (binascii.Error, ValueError):
            raise GitHubError(502, _UNEXPECTED) from None
        return RepoFile(
            path=str(data.get("path") or clean),
            sha=str(data.get("sha") or ""),
            size=size,
            text=text,
        )

    def list_commits(
        self, branch: str | None = None, since: datetime | None = None, limit: int = 30
    ) -> list[Commit]:
        """Newest first, optionally limited to one branch and to commits after a date."""
        limit = _limit(limit)
        params: dict[str, Any] = {"per_page": limit}
        if branch:
            params["sha"] = branch
        if since:
            params["since"] = _utc_z(since)
        data = _expect(
            self._get(f"{self._repo_path()}/commits", what="the commits", params=params), list
        )
        return [_commit(c) for c in data if isinstance(c, dict)][:limit]

    def commits_since(self, base: str, head: str, limit: int = 50) -> list[Commit]:
        """Commits after `base` up to `head`, oldest first. Keeps the newest `limit`."""
        base, head = _clean_ref(base), _clean_ref(head)
        limit = max(1, limit)
        data = self._get(
            f"{self._repo_path()}/compare/{quote(base, safe='/')}...{quote(head, safe='/')}",
            what=f"the comparison {base}...{head}",
        )
        commits = _expect(data, dict).get("commits") or []
        return [_commit(c) for c in commits if isinstance(c, dict)][-limit:]

    def list_open_issues(self, limit: int = 30) -> list[Issue]:
        """Open issues, most recently updated first. Pull requests are left out."""
        limit = _limit(limit)
        data = _expect(
            self._get(
                f"{self._repo_path()}/issues",
                what="the issues",
                params={
                    "state": "open",
                    "sort": "updated",
                    "direction": "desc",
                    "per_page": 100,
                },
            ),
            list,
        )
        issues = []
        for item in data:
            if not isinstance(item, dict) or "pull_request" in item:
                continue
            labels = tuple(
                str(label.get("name", "")) if isinstance(label, dict) else str(label)
                for label in item.get("labels") or []
            )
            issues.append(
                Issue(
                    number=int(item.get("number") or 0),
                    title=str(item.get("title") or ""),
                    labels=labels,
                    url=item.get("html_url"),
                    updated_at=item.get("updated_at"),
                )
            )
        return issues[:limit]

    def list_branches(self, limit: int = 30) -> list[Branch]:
        limit = _limit(limit)
        data = _expect(
            self._get(
                f"{self._repo_path()}/branches",
                what="the branches",
                params={"per_page": limit},
            ),
            list,
        )
        return [
            Branch(
                name=str(b.get("name") or ""),
                sha=(b.get("commit") or {}).get("sha"),
                protected=bool(b.get("protected", False)),
            )
            for b in data
            if isinstance(b, dict)
        ][:limit]


def get_github_factory() -> Callable[[str, str], GitHubClient]:
    """FastAPI dependency. Tests override it to inject a mock transport."""
    token = get_settings().github_token

    def factory(owner: str, repo: str) -> GitHubClient:
        return GitHubClient(owner, repo, token=token)

    return factory