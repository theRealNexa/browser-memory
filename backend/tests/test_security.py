def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_rejects_foreign_host(client):
    res = client.get("/api/health", headers={"Host": "evil.example"})
    assert res.status_code == 400


def test_accepts_localhost_host(client):
    res = client.get("/api/health", headers={"Host": "localhost:8000"})
    assert res.status_code == 200


def test_blocks_cross_site_write(client):
    res = client.post("/api/health", headers={"Origin": "https://evil.example"})
    assert res.status_code == 403


def test_allows_writes_without_origin_same_origin_and_extension(client):
    # 405 means the guard let the request through to routing (health is GET-only).
    assert client.post("/api/health").status_code == 405
    same = client.post("/api/health", headers={"Origin": "http://127.0.0.1:8000"})
    assert same.status_code == 405
    ext = client.post("/api/health", headers={"Origin": "chrome-extension://abcdefghijklmnopabcdefghijklmnop"})
    assert ext.status_code == 405