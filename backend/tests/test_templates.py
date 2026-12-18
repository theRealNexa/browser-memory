import re

import pytest

from app.services.templates import render_state_files


def render(**overrides):
    args = {
        "project_name": "Browser Memory",
        "repo": "theRealNexa/browser-memory",
        "default_branch": "main",
    }
    return {f.path: f for f in render_state_files(**{**args, **overrides})}


# --- service --------------------------------------------------------------------


def test_renders_the_three_state_files_in_a_fixed_order():
    files = render_state_files(
        project_name="P", repo="o/r", default_branch="main"
    )
    assert [f.path for f in files] == ["AGENTS.md", "HANDOFF.md", "DECISIONS.md"]
    for f in files:
        assert f.purpose
        assert f.content.endswith("\n")
        assert not f.content.endswith("\n\n")


def test_output_is_deterministic():
    assert render() == render()


def test_agents_md_says_to_read_the_handoff_first_and_keep_it_current():
    agents = render()["AGENTS.md"].content
    assert "Read `HANDOFF.md` first" in agents
    assert "Update `HANDOFF.md` after every meaningful chunk of work" in agents
    assert agents.index("Read `HANDOFF.md` first") < agents.index("Read `DECISIONS.md`")


def test_agents_md_covers_the_safety_rules_and_the_read_only_fallback():
    agents = render()["AGENTS.md"].content
    assert "Never force-push" in agents
    assert "Never commit secrets" in agents
    assert "Do not say something works unless you ran it" in agents
    assert "If you cannot write to the repository" in agents


def test_project_details_are_filled_in():
    files = render(project_name="My App", repo="acme/my-app", default_branch="develop")
    agents = files["AGENTS.md"].content
    assert "acme/my-app" in agents
    assert 'project "My App"' in agents
    assert agents.count("`develop`") == 2
    assert "# Handoff: My App" in files["HANDOFF.md"].content
    assert "# Decisions: My App" in files["DECISIONS.md"].content


def test_no_placeholder_is_left_unfilled():
    for f in render().values():
        assert not re.search(r"\{(project|repo|branch)\}", f.content)
        assert "{" not in f.content
        assert "}" not in f.content


def test_handoff_template_has_every_section():
    handoff = render()["HANDOFF.md"].content
    for heading in (
        "## Goal",
        "## Current state",
        "## Done",
        "## In progress",
        "## Next steps",
        "## Open questions",
        "## How to run and test",
        "## Key files",
    ):
        assert heading in handoff


def test_decisions_template_documents_the_entry_format():
    decisions = render()["DECISIONS.md"].content
    for field in ("**Decision:**", "**Why:**", "**Rejected:**", "**Consequences:**"):
        assert field in decisions


def test_a_project_name_cannot_add_lines_or_headings():
    files = render(project_name="Evil\n# Injected\n\n- item")
    for f in files.values():
        assert "\n# Injected" not in f.content
    assert "# Handoff: Evil # Injected - item\n" in files["HANDOFF.md"].content


def test_a_project_name_that_looks_like_a_placeholder_is_not_expanded():
    files = render(project_name="{repo}", repo="acme/app")
    assert "# Handoff: {repo}\n" in files["HANDOFF.md"].content
    assert 'project "{repo}"' in files["AGENTS.md"].content


# --- API ------------------------------------------------------------------------


def create_project(client, **overrides):
    body = {"name": "Browser Memory", "github_owner": "theRealNexa", "github_repo": "browser-memory"}
    res = client.post("/api/projects", json={**body, **overrides})
    assert res.status_code == 201
    return res.json()["id"]


def test_endpoint_returns_the_files_for_a_project(client):
    project_id = create_project(client, default_branch="develop")
    res = client.get(f"/api/projects/{project_id}/templates")
    assert res.status_code == 200
    files = res.json()["files"]
    assert [f["path"] for f in files] == ["AGENTS.md", "HANDOFF.md", "DECISIONS.md"]
    assert all(f["purpose"] and f["content"] for f in files)
    agents = files[0]["content"]
    assert "theRealNexa/browser-memory" in agents
    assert "`develop`" in agents


def test_endpoint_uses_the_current_project_name(client):
    project_id = create_project(client)
    client.patch(f"/api/projects/{project_id}", json={"name": "Renamed"})
    files = client.get(f"/api/projects/{project_id}/templates").json()["files"]
    assert "# Handoff: Renamed" in files[1]["content"]


def test_endpoint_for_an_unknown_project_is_404(client):
    res = client.get("/api/projects/proj_missing/templates")
    assert res.status_code == 404
    assert res.json()["detail"] == "Project not found."


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_endpoint_is_read_only(client, method):
    project_id = create_project(client)
    res = getattr(client, method)(f"/api/projects/{project_id}/templates")
    assert res.status_code == 405