import uuid


def make(client, provider="chatgpt", email="user@example.com", name="Personal GPT"):
    return client.post(
        "/api/accounts", json={"provider": provider, "email": email, "display_name": name}
    )


def test_create_returns_backend_generated_id(client):
    res = make(client)
    assert res.status_code == 201
    body = res.json()
    assert body["id"].startswith("acct_")
    uuid.UUID(body["id"].removeprefix("acct_"))  # valid UUID
    assert body["provider"] == "chatgpt"
    assert body["display_name"] == "Personal GPT"


def test_ids_are_unique(client):
    a = make(client, email="a@example.com").json()["id"]
    b = make(client, email="b@example.com").json()["id"]
    assert a != b


def test_client_cannot_choose_the_id(client):
    res = client.post(
        "/api/accounts",
        json={
            "id": "acct_mine",
            "provider": "claude",
            "email": "x@example.com",
            "display_name": "X",
        },
    )
    assert res.status_code == 422


def test_list_and_get(client):
    first = make(client, email="a@example.com").json()
    make(client, provider="claude", email="b@example.com", name="Research Claude")
    listing = client.get("/api/accounts").json()
    assert [a["display_name"] for a in listing] == ["Personal GPT", "Research Claude"]
    assert client.get(f"/api/accounts/{first['id']}").json() == first


def test_duplicate_provider_email_is_rejected_case_and_whitespace_insensitive(client):
    assert make(client, email="User@Example.com").status_code == 201
    res = make(client, email="  user@example.COM ")
    assert res.status_code == 409
    assert "already registered" in res.json()["detail"]
    assert len(client.get("/api/accounts").json()) == 1


def test_same_email_allowed_for_different_providers(client):
    assert make(client, provider="chatgpt").status_code == 201
    assert make(client, provider="claude").status_code == 201
    assert make(client, provider="gemini").status_code == 201


def test_validation_errors(client):
    assert make(client, email="not-an-email").status_code == 422
    assert make(client, name="   ").status_code == 422
    assert make(client, provider="other").status_code == 422
    assert make(client, name="x" * 81).status_code == 422


def test_update_name_and_email(client):
    acct = make(client).json()
    res = client.patch(
        f"/api/accounts/{acct['id']}",
        json={"display_name": "Renamed", "email": "new@example.com"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["display_name"] == "Renamed"
    assert body["email"] == "new@example.com"
    assert body["id"] == acct["id"]  # ID never changes


def test_update_cannot_change_provider_or_be_empty(client):
    acct = make(client).json()
    assert client.patch(f"/api/accounts/{acct['id']}", json={"provider": "claude"}).status_code == 422
    assert client.patch(f"/api/accounts/{acct['id']}", json={}).status_code == 422


def test_update_to_duplicate_email_is_rejected(client):
    make(client, email="a@example.com")
    other = make(client, email="b@example.com").json()
    res = client.patch(f"/api/accounts/{other['id']}", json={"email": "A@example.com"})
    assert res.status_code == 409


def test_update_keeping_own_email_is_fine(client):
    acct = make(client).json()
    res = client.patch(f"/api/accounts/{acct['id']}", json={"email": "USER@example.com"})
    assert res.status_code == 200


def test_delete(client):
    acct = make(client).json()
    assert client.delete(f"/api/accounts/{acct['id']}").status_code == 204
    assert client.get(f"/api/accounts/{acct['id']}").status_code == 404
    assert client.get("/api/accounts").json() == []


def test_not_found(client):
    assert client.get("/api/accounts/acct_missing").status_code == 404
    assert client.patch("/api/accounts/acct_missing", json={"display_name": "x"}).status_code == 404
    assert client.delete("/api/accounts/acct_missing").status_code == 404