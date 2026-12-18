"""GitHub client tests. No network: every request goes through httpx.MockTransport."""

import base64
from datetime import datetime, timezone

import httpx
import pytest

from app.config import get_settings
from app.services.github import (
    MAX_FILE_BYTES,
    GitHubClient,
    GitHubError,
    GitHubNotFound,
    get_github_factory,
)

SECRET = "ghp_secret_token_value"
REPO_PATH = "/repos/theRealNexa/browser-memory"


def respond(status=200, json=None, headers=None):
    """A mock handler that records the requests it receives."""

    def handler(request):
        handler.requests.append(request)
        return httpx.Response(status, json=json, headers=headers)

    handler.requests = []
    return handler


def make_client(handler, token=SECRET, owner="theRealNexa", repo="browser-memory"):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return GitHubClient(owner, repo, token=token, http=http)


def file_payload(text, path="HANDOFF.md", sha="abc"):
    raw = text.encode()
    return {
        "type": "file",
        "encoding": "base64",
        "path": path,
        "sha": sha,
        "size": len(raw),
        "content": base64.encodebytes(raw).decode(),  # GitHub wraps lines with newlines
    }


def commit_item(sha, message="Subject line\n\nBody text", name="Ada", date="2026-12-10T10:00:00Z"):
    return {
        "sha": sha,
        "html_url": f"https://github.com/o/r/commit/{sha}",
        "commit": {"message": message, "author": {"name": name, "date": date}},
    }


def failure(client_call):
    with pytest.raises(GitHubError) as exc:
        client_call()
    return exc.value


# --- requests -------------------------------------------------------------------


def test_get_repo_parses_the_response_and_sends_expected_headers():
    handler = respond(
        json={"full_name": "theRealNexa/browser-memory", "default_branch": "main", "private": True}
    )
    client = make_client(handler)
    info = client.get_repo()
    assert (info.full_name, info.default_branch, info.private) == (
        "theRealNexa/browser-memory",
        "main",
        True,
    )
    request = handler.requests[0]
    assert request.method == "GET"
    assert request.url.path == REPO_PATH
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    assert request.headers["accept"] == "application/vnd.github+json"
    assert request.headers["x-github-api-version"] == "2022-11-28"
    assert request.headers["user-agent"] == "browser-memory"
    assert client.authenticated is True


def test_without_a_token_no_authorization_header_is_sent():
    handler = respond(json={"full_name": "a/b", "default_branch": "main"})
    client = make_client(handler, token=None)
    client.get_repo()
    assert "authorization" not in handler.requests[0].headers
    assert client.authenticated is False


def test_owner_and_repo_are_url_quoted():
    handler = respond(json={})
    make_client(handler, owner="a b", repo="c/d").get_repo()
    assert handler.requests[0].url.raw_path == b"/repos/a%20b/c%2Fd"


# --- files ----------------------------------------------------------------------


def test_get_file_decodes_content_and_passes_the_ref():
    handler = respond(json=file_payload("# Handoff\nDone: schema\n", path="docs/HANDOFF.md"))
    file = make_client(handler).get_file("docs/HANDOFF.md", ref="main")
    assert file.text == "# Handoff\nDone: schema\n"
    assert file.path == "docs/HANDOFF.md"
    assert file.sha == "abc"
    request = handler.requests[0]
    assert request.url.path == f"{REPO_PATH}/contents/docs/HANDOFF.md"
    assert request.url.params["ref"] == "main"


def test_get_file_without_a_ref_sends_no_ref():
    handler = respond(json=file_payload("x"))
    make_client(handler).get_file("HANDOFF.md")
    assert "ref" not in handler.requests[0].url.params


def test_get_file_missing_is_a_not_found_error_naming_the_file():
    err = failure(lambda: make_client(respond(404, {"message": "Not Found"})).get_file("HANDOFF.md"))
    assert isinstance(err, GitHubNotFound)
    assert err.status_code == 404
    assert "HANDOFF.md" in err.detail


def test_get_file_rejects_a_directory():
    err = failure(lambda: make_client(respond(json=[{"name": "a"}])).get_file("docs"))
    assert err.status_code == 422
    assert "directory" in err.detail


def test_get_file_rejects_symlinks_and_submodules():
    err = failure(lambda: make_client(respond(json={"type": "symlink", "size": 5})).get_file("x"))
    assert err.status_code == 422
    assert "symlink" in err.detail


def test_get_file_rejects_oversized_files():
    payload = {"type": "file", "encoding": "none", "size": MAX_FILE_BYTES + 1, "content": ""}
    err = failure(lambda: make_client(respond(json=payload)).get_file("big.md"))
    assert err.status_code == 422
    assert "too large" in err.detail


@pytest.mark.parametrize("path", ["", "/x", "../x", "a/../b", "a//b", ".", "a/"])
def test_get_file_rejects_unsafe_paths_before_any_request(path):
    handler = respond(json=file_payload("x"))
    with pytest.raises(ValueError):
        make_client(handler).get_file(path)
    assert handler.requests == []


# --- commits --------------------------------------------------------------------


def test_list_commits_sends_branch_since_and_limit_and_parses_items():
    handler = respond(json=[commit_item("c2"), commit_item("c1", message="", name="Bo")])
    since = datetime(2026, 12, 1, tzinfo=timezone.utc)
    commits = make_client(handler).list_commits(branch="main", since=since, limit=5)
    params = handler.requests[0].url.params
    assert handler.requests[0].url.path == f"{REPO_PATH}/commits"
    assert params["sha"] == "main"
    assert params["since"] == "2026-12-01T00:00:00Z"
    assert params["per_page"] == "5"
    assert [c.sha for c in commits] == ["c2", "c1"]
    assert commits[0].message == "Subject line"  # first line only
    assert commits[0].author == "Ada"
    assert commits[0].date == "2026-12-10T10:00:00Z"
    assert commits[0].url == "https://github.com/o/r/commit/c2"
    assert commits[1].message == ""


def test_a_naive_since_is_treated_as_utc():
    handler = respond(json=[])
    make_client(handler).list_commits(since=datetime(2026, 12, 1, 12, 30, 15))
    assert handler.requests[0].url.params["since"] == "2026-12-01T12:30:15Z"


def test_list_commits_clamps_the_page_size():
    handler = respond(json=[])
    client = make_client(handler)
    client.list_commits(limit=1000)
    client.list_commits(limit=0)
    assert [r.url.params["per_page"] for r in handler.requests] == ["100", "1"]


def test_commits_since_uses_compare_and_keeps_the_newest_in_order():
    items = [commit_item("c1"), commit_item("c2"), commit_item("c3")]
    handler = respond(json={"commits": items})
    commits = make_client(handler).commits_since("abc123", "main", limit=2)
    assert handler.requests[0].url.path == f"{REPO_PATH}/compare/abc123...main"
    assert [c.sha for c in commits] == ["c2", "c3"]


def test_commits_since_with_unknown_base_is_not_found():
    err = failure(lambda: make_client(respond(404, {})).commits_since("nope", "main"))
    assert isinstance(err, GitHubNotFound)
    assert "nope...main" in err.detail


@pytest.mark.parametrize(("base", "head"), [("", "main"), ("abc", ""), ("a b", "main")])
def test_commits_since_rejects_bad_refs(base, head):
    with pytest.raises(ValueError):
        make_client(respond(json={})).commits_since(base, head)


# --- issues and branches --------------------------------------------------------


def test_open_issues_skip_pull_requests_and_respect_the_limit():
    items = [
        {"number": 1, "title": "A", "labels": [{"name": "bug"}, "raw"], "html_url": "u1",
         "updated_at": "t1"},
        {"number": 2, "title": "A pull request", "pull_request": {}, "labels": []},
        {"number": 3, "title": "C", "labels": [], "html_url": "u3", "updated_at": "t3"},
        {"number": 4, "title": "D", "labels": []},
    ]
    handler = respond(json=items)
    issues = make_client(handler).list_open_issues(limit=2)
    params = handler.requests[0].url.params
    assert handler.requests[0].url.path == f"{REPO_PATH}/issues"
    assert params["state"] == "open"
    assert [i.number for i in issues] == [1, 3]
    assert issues[0].labels == ("bug", "raw")
    assert issues[0].url == "u1"


def test_list_branches_parses_items():
    handler = respond(
        json=[
            {"name": "main", "commit": {"sha": "s1"}, "protected": True},
            {"name": "dev", "commit": {"sha": "s2"}},
        ]
    )
    branches = make_client(handler).list_branches()
    assert handler.requests[0].url.path == f"{REPO_PATH}/branches"
    assert [(b.name, b.sha, b.protected) for b in branches] == [
        ("main", "s1", True),
        ("dev", "s2", False),
    ]


# --- error mapping --------------------------------------------------------------


def test_a_rejected_token_maps_to_502_and_is_never_echoed():
    err = failure(lambda: make_client(respond(401, {"message": "Bad credentials"})).get_repo())
    assert err.status_code == 502
    assert "GITHUB_TOKEN" in err.detail
    assert SECRET not in err.detail


def test_not_found_explains_a_missing_token():
    err = failure(lambda: make_client(respond(404, {}), token=None).get_repo())
    assert isinstance(err, GitHubNotFound)
    assert "GITHUB_TOKEN is not set" in err.detail


def test_not_found_with_a_token_says_it_may_not_see_the_repo():
    err = failure(lambda: make_client(respond(404, {})).get_repo())
    assert "token cannot see it" in err.detail
    assert SECRET not in err.detail


def test_rate_limit_with_reset_header_reports_when_it_resets():
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1798761600"}
    err = failure(lambda: make_client(respond(403, {}, headers)).get_repo())
    assert err.status_code == 429
    assert "rate limit" in err.detail
    assert "2027-01-01" in err.detail


def test_rate_limit_with_retry_after_reports_the_wait():
    err = failure(lambda: make_client(respond(429, {}, {"retry-after": "30"})).get_repo())
    assert err.status_code == 429
    assert "30 seconds" in err.detail


def test_rate_limit_without_headers_still_maps_to_429():
    err = failure(lambda: make_client(respond(429, {})).get_repo())
    assert err.status_code == 429


def test_a_plain_403_is_a_permission_error_not_a_rate_limit():
    err = failure(lambda: make_client(respond(403, {"message": "Forbidden"})).get_repo())
    assert err.status_code == 502
    assert "permission" in err.detail


@pytest.mark.parametrize(("status", "word"), [(500, "unavailable"), (503, "unavailable"), (418, "unexpected")])
def test_other_statuses_map_to_502(status, word):
    err = failure(lambda: make_client(respond(status, {})).get_repo())
    assert err.status_code == 502
    assert word in err.detail


def test_network_failure_maps_to_502():
    def handler(request):
        raise httpx.ConnectError("boom")

    err = failure(lambda: make_client(handler).get_repo())
    assert err.status_code == 502
    assert "Could not reach GitHub" in err.detail


def test_timeout_maps_to_504():
    def handler(request):
        raise httpx.ReadTimeout("slow")

    err = failure(lambda: make_client(handler).get_repo())
    assert err.status_code == 504


def test_unexpected_json_shape_maps_to_502():
    err = failure(lambda: make_client(respond(json=[1, 2])).get_repo())
    assert err.status_code == 502


def test_non_json_body_maps_to_502():
    def handler(request):
        return httpx.Response(200, text="<html>not json</html>")

    err = failure(lambda: make_client(handler).get_repo())
    assert err.status_code == 502


# --- settings and factory -------------------------------------------------------


def test_token_comes_from_the_environment_and_stays_out_of_repr(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", f"  {SECRET} ")
    settings = get_settings()
    assert settings.github_token == SECRET
    assert SECRET not in repr(settings)


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_blank_token_means_unauthenticated(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    else:
        monkeypatch.setenv("GITHUB_TOKEN", value)
    assert get_settings().github_token is None


def test_the_default_factory_builds_an_authenticated_client_from_the_environment(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", SECRET)
    with get_github_factory()("o", "r") as client:
        assert client.authenticated is True
    monkeypatch.delenv("GITHUB_TOKEN")
    with get_github_factory()("o", "r") as client:
        assert client.authenticated is False


# --- status endpoint ------------------------------------------------------------


def create_project(client):
    res = client.post(
        "/api/projects",
        json={"name": "P", "github_owner": "theRealNexa", "github_repo": "browser-memory"},
    )
    assert res.status_code == 201
    return res.json()["id"]


def use_github(client, handler, token=SECRET):
    def factory(owner, repo):
        http = httpx.Client(transport=httpx.MockTransport(handler))
        return GitHubClient(owner, repo, token=token, http=http)

    client.app.dependency_overrides[get_github_factory] = lambda: factory


def test_status_reports_the_repository_and_whether_a_token_is_set(client):
    handler = respond(
        json={"full_name": "theRealNexa/browser-memory", "default_branch": "main", "private": False}
    )
    use_github(client, handler)
    project_id = create_project(client)
    res = client.get(f"/api/projects/{project_id}/github/status")
    assert res.status_code == 200
    assert res.json() == {
        "full_name": "theRealNexa/browser-memory",
        "default_branch": "main",
        "private": False,
        "token_configured": True,
    }
    assert handler.requests[0].url.path == REPO_PATH


def test_status_shows_when_no_token_is_configured(client):
    use_github(client, respond(json={"full_name": "a/b", "default_branch": "main"}), token=None)
    project_id = create_project(client)
    assert client.get(f"/api/projects/{project_id}/github/status").json()["token_configured"] is False


def test_status_for_an_unknown_project_is_404(client):
    use_github(client, respond(json={}))
    res = client.get("/api/projects/proj_missing/github/status")
    assert res.status_code == 404
    assert res.json()["detail"] == "Project not found."


@pytest.mark.parametrize(
    ("upstream", "headers", "expected"),
    [(404, None, 404), (401, None, 502), (403, {"x-ratelimit-remaining": "0"}, 429)],
)
def test_github_failures_become_clear_api_errors(client, upstream, headers, expected):
    use_github(client, respond(upstream, {}, headers))
    project_id = create_project(client)
    res = client.get(f"/api/projects/{project_id}/github/status")
    assert res.status_code == expected
    assert isinstance(res.json()["detail"], str)
    assert SECRET not in res.text