def test_accounts_page_served(client):
    res = client.get("/accounts")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "Browser Memory accounts" in res.text


def test_accounts_page_offers_every_provider(client):
    html = client.get("/accounts").text
    for provider in ("chatgpt", "claude", "gemini"):
        assert f'value="{provider}"' in html


def test_static_assets_served(client):
    assert client.get("/static/accounts.js").status_code == 200
    assert client.get("/static/accounts.css").status_code == 200