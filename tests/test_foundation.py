import csv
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


def test_runtime_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    with TestClient(create_app()) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503


def test_redacted_monitoring(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="uvicorn.error")
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/v1/outlets/private_alias/engagement/published?q=private_text"
        )
    event = next(
        json.loads(r.message)
        for r in caplog.records
        if r.message.startswith('{"event": "api_response"')
    )
    assert event["request_id"] == response.headers["x-request-id"]
    assert event["status"] == 200 and event["duration_ms"] >= 0
    assert event["route"].endswith("/outlets/{outlet}/engagement/published")
    assert "private" not in json.dumps(event)
    assert response.headers["server-timing"].startswith("app;dur=")


def test_api_checklist() -> None:
    root = Path("resource")
    paths = json.loads((root / "openapi.json").read_text())["paths"]
    expected = {
        (verb.upper(), path)
        for path, methods in paths.items()
        if path.startswith("/api/")
        for verb in methods
    }
    with (root / "backend-api-checks.csv").open(newline="") as src:
        rows = list(csv.reader(src))
    html = (root / "backend-checklist.html").read_text()
    data, _ = json.JSONDecoder().raw_decode(html.split("const data=", 1)[1])
    assert data[2] == rows
    assert len(rows) - 1 == len(expected)
    assert {(r[2], r[3]) for r in rows[1:]} == expected
    callbacks = {"/api/v1/payments/callback", "/api/v1/observations/callback"}
    for contract, browser, method, path, evidence in rows[1:]:
        assert contract == "✓" and evidence.strip()
        if path in callbacks:
            assert method == "POST" and not browser
        else:
            assert browser in ("", "✓")
