import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_ready_on_migrated_postgres() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["x-request-id"]


def test_outage_preserves_liveness() -> None:
    config = Settings(postgres_host="127.0.0.1", postgres_port=1)
    with TestClient(create_app(config)) as client:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json() == {
            "code": "service_unavailable",
            "message": "Service Unavailable",
            "field_errors": {},
            "request_id": response.headers["x-request-id"],
        }
        assert client.get("/health/live").status_code == 200


def test_pending_revision() -> None:
    app = create_app()
    with TestClient(app) as client:
        app.state.head = "upcoming"
        assert client.get("/health/ready").status_code == 503


@pytest.mark.parametrize(
    ("url", "status"),
    [
        ("/missing", 404),
        ("/health/live", 405),
        ("/test?quantity=private_value", 422),
        ("/failure", 500),
    ],
)
def test_errors(url: str, status: int) -> None:
    app = create_app()

    @app.post("/test")
    def sample(quantity: int) -> int:
        return quantity

    @app.post("/failure")
    def failure() -> None:
        raise RuntimeError("private_value")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(url)
        assert response.status_code == status
        body = response.json()
        assert body["request_id"] == response.headers["x-request-id"]
        assert body["code"] and body["message"]
        assert "private_value" not in response.text
        if status == 422:
            assert "query.quantity" in body["field_errors"]
        if status == 405:
            assert "GET" in response.headers["allow"]


def test_openapi_contract() -> None:
    assert create_app().openapi() == json.loads(
        Path("resource/openapi.json").read_text()
    )
