import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        database_url=SecretStr(
            "postgresql+psycopg://localhost/absent?host=/nonexistent"
        ),
        storage_root=tmp_path,
    )
    app = create_app(settings)

    @app.get("/failure")
    def fail():
        raise RuntimeError("sensitive")

    with TestClient(app) as client:
        yield client


def test_health_and_storage(client, tmp_path):
    response = client.get("/api/v1/health")
    assert response.json() == {"status": "ok", "service": "datamind-api"}
    assert response.headers["x-request-id"]
    assert all(
        (tmp_path / folder).is_dir() for folder in ("tmp", "projects", "incoming")
    )


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/api/v1/health/db", 503, "database_unavailable"),
        ("/missing", 404, "http_error"),
        ("/failure", 500, "internal_error"),
    ],
)
def test_sanitized_errors(client, path, status, code):
    response = client.get(path)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]
    assert "sensitive" not in response.text and "nonexistent" not in response.text


def test_cors(client):
    for origin in ("http://localhost:3000", "https://untrusted.invalid"):
        response = client.get("/api/v1/health", headers={"Origin": origin})
        assert response.headers.get("access-control-allow-origin") == (
            origin if "localhost" in origin else None
        )


@pytest.mark.skipif(
    not (Path(".env").exists() or os.getenv("DATABASE_URL")),
    reason="Needs configured PostgreSQL",
)
def test_configured_postgres(tmp_path):
    with TestClient(create_app(Settings(storage_root=tmp_path))) as client:
        response = client.get("/api/v1/health/db")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "postgresql"}
