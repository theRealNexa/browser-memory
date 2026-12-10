import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BM_DB_PATH", str(tmp_path / "test.db"))
    # base_url matters: TrustedHostMiddleware rejects the default "testserver" host.
    return TestClient(create_app(), base_url="http://127.0.0.1:8000")