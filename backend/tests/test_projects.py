import pytest


def make_project(client, owner="theRealNexa", repo="browser-memory", name="Browser Memory", **extra):
    body = {"name": name, "github_owner": owner, "github_repo": repo, **extra}
    return client.post("/api/projects", json=body)


def make_account(client, provider="claude", email="a@example.com", name="Account"):
    res = client.post(
        "/api/accounts", json={"provider": provider, "email": email, "display_name": name}
    )
    assert res.status_code == 201
    return res.json()


def set_chain(client, project_id, account_ids):
    return client.put(f"/api/projects/{project_id}/accounts", json={"account_ids": account_ids})


def chain_ids(project):
    return [a["id"] for a in project["accounts"]]


# --- create / read ----------------------------------------------------------------


def test_create_returns_backend_generated_id_and_defaults(client):
    res = make_project(client)
    assert res.status_code == 201
    body = res.json()
    assert body["id"].startswith("proj_")
    assert body["github_owner"] == "theRealNexa"
    assert body["github_repo"] == "browser-memory"
    assert body["default_branch"] == "main"
    assert body["accounts"] == []


def test_ids_are_unique(client):
    a = make_project(client, repo="one").json()["id"]
    b = make_project(client, repo="two").json()["id"]
    assert a != b


def test_client_cannot_choose_the_id(client):
    res = client.post(
        "/api/projects",
        json={"id": "proj_mine", "name": "P", "github_owner": "o", "github_repo": "r"},
    )
    assert res.status_code == 422


def test_default_branch_can_be_set(client):
    res = make_project(client, default_branch="release/v1")
    assert res.status_code == 201
    assert res.json()["default_branch"] == "release/v1"


def test_inputs_are_trimmed(client):
    res = make_project(client, owner="  theRealNexa ", repo=" browser-memory  ", name="  P  ")
    assert res.status_code == 201
    body = res.json()
    assert (body["github_owner"], body["github_repo"], body["name"]) == (
        "theRealNexa",
        "browser-memory",
        "P",
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"name": "x" * 81},
        {"owner": "-bad"},
        {"owner": "bad-"},
        {"owner": "a" * 40},
        {"owner": "has space"},
        {"owner": "has/slash"},
        {"repo": ""},
        {"repo": "."},
        {"repo": ".."},
        {"repo": "bad/repo"},
        {"repo": "has space"},
        {"repo": "r" * 101},
        {"default_branch": "bad branch"},
        {"default_branch": "../x"},
        {"default_branch": "-x"},
        {"default_branch": "feature/"},
        {"default_branch": "a//b"},
        {"default_branch": "topic.lock"},
    ],
)
def test_validation_errors(client, overrides):
    assert make_project(client, **overrides).status_code == 422


def test_duplicate_repo_is_rejected_ignoring_case(client):
    assert make_project(client, owner="TheRealNexa", repo="Browser-Memory").status_code == 201
    res = make_project(client, owner="therealnexa", repo="browser-memory", name="Other")
    assert res.status_code == 409
    assert "already registered" in res.json()["detail"]
    assert len(client.get("/api/projects").json()) == 1


def test_list_and_get(client):
    first = make_project(client, repo="one", name="One").json()
    make_project(client, repo="two", name="Two")
    listing = client.get("/api/projects").json()
    assert {p["name"] for p in listing} == {"One", "Two"}
    assert client.get(f"/api/projects/{first['id']}").json() == first


def test_not_found(client):
    assert client.get("/api/projects/proj_missing").status_code == 404
    assert client.patch("/api/projects/proj_missing", json={"name": "x"}).status_code == 404
    assert client.delete("/api/projects/proj_missing").status_code == 404
    assert set_chain(client, "proj_missing", []).status_code == 404


# --- update / delete --------------------------------------------------------------


def test_update_name_and_branch(client):
    project = make_project(client).json()
    res = client.patch(
        f"/api/projects/{project['id']}", json={"name": "Renamed", "default_branch": "develop"}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Renamed"
    assert body["default_branch"] == "develop"
    assert body["id"] == project["id"]
    assert body["github_owner"] == project["github_owner"]
    assert body["github_repo"] == project["github_repo"]


def test_update_cannot_change_repo_or_be_empty(client):
    project = make_project(client).json()
    url = f"/api/projects/{project['id']}"
    assert client.patch(url, json={"github_repo": "other"}).status_code == 422
    assert client.patch(url, json={"github_owner": "other"}).status_code == 422
    assert client.patch(url, json={}).status_code == 422
    assert client.patch(url, json={"default_branch": "bad branch"}).status_code == 422


def test_delete_project_keeps_its_accounts(client):
    account = make_account(client)
    project = make_project(client).json()
    set_chain(client, project["id"], [account["id"]])
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
    assert client.get(f"/api/accounts/{account['id']}").status_code == 200


# --- account chain ----------------------------------------------------------------


def test_chain_keeps_the_order_given(client):
    a = make_account(client, email="a@example.com")
    b = make_account(client, provider="chatgpt", email="b@example.com")
    c = make_account(client, provider="gemini", email="c@example.com")
    project = make_project(client).json()
    res = set_chain(client, project["id"], [c["id"], a["id"], b["id"]])
    assert res.status_code == 200
    assert chain_ids(res.json()) == [c["id"], a["id"], b["id"]]
    assert chain_ids(client.get(f"/api/projects/{project['id']}").json()) == [
        c["id"],
        a["id"],
        b["id"],
    ]


def test_chain_can_be_reordered_shrunk_and_cleared(client):
    a = make_account(client, email="a@example.com")
    b = make_account(client, email="b@example.com")
    c = make_account(client, email="c@example.com")
    project = make_project(client).json()
    set_chain(client, project["id"], [a["id"], b["id"], c["id"]])
    assert chain_ids(set_chain(client, project["id"], [c["id"], b["id"]]).json()) == [
        c["id"],
        b["id"],
    ]
    assert chain_ids(set_chain(client, project["id"], [b["id"]]).json()) == [b["id"]]
    assert set_chain(client, project["id"], []).json()["accounts"] == []


def test_chain_rejects_duplicates(client):
    a = make_account(client)
    project = make_project(client).json()
    assert set_chain(client, project["id"], [a["id"], a["id"]]).status_code == 422


def test_chain_rejects_unknown_account_and_keeps_the_old_chain(client):
    a = make_account(client)
    project = make_project(client).json()
    set_chain(client, project["id"], [a["id"]])
    res = set_chain(client, project["id"], [a["id"], "acct_missing"])
    assert res.status_code == 422
    assert "acct_missing" in str(res.json()["detail"])
    assert chain_ids(client.get(f"/api/projects/{project['id']}").json()) == [a["id"]]


def test_chain_has_a_length_limit(client):
    project = make_project(client).json()
    assert set_chain(client, project["id"], [f"acct_{i}" for i in range(21)]).status_code == 422


def test_chain_rejects_unexpected_fields(client):
    project = make_project(client).json()
    res = client.put(
        f"/api/projects/{project['id']}/accounts", json={"account_ids": [], "extra": 1}
    )
    assert res.status_code == 422


def test_deleting_an_account_removes_it_from_the_chain(client):
    a = make_account(client, email="a@example.com")
    b = make_account(client, email="b@example.com")
    project = make_project(client).json()
    set_chain(client, project["id"], [a["id"], b["id"]])
    client.delete(f"/api/accounts/{a['id']}")
    assert chain_ids(client.get(f"/api/projects/{project['id']}").json()) == [b["id"]]


def test_an_account_can_serve_several_projects(client):
    a = make_account(client)
    p1 = make_project(client, repo="one").json()
    p2 = make_project(client, repo="two").json()
    assert set_chain(client, p1["id"], [a["id"]]).status_code == 200
    assert set_chain(client, p2["id"], [a["id"]]).status_code == 200


def test_list_includes_each_projects_chain(client):
    a = make_account(client, email="a@example.com")
    b = make_account(client, email="b@example.com")
    p1 = make_project(client, repo="one", name="One").json()
    p2 = make_project(client, repo="two", name="Two").json()
    set_chain(client, p1["id"], [b["id"], a["id"]])
    chains = {p["name"]: chain_ids(p) for p in client.get("/api/projects").json()}
    assert chains == {"One": [b["id"], a["id"]], "Two": []}
    assert p2["accounts"] == []