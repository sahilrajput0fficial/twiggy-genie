"""API tests for request correlation (X-Request-ID) and uniform error envelopes.

Uses FastAPI's TestClient without entering the lifespan context so these tests
run in milliseconds with no live DB or MCP session required.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


def test_health_generates_request_id_header() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert response.headers.get("X-Request-ID")


def test_custom_request_id_is_echoed_back() -> None:
    custom_id = "req-demo-123"
    response = client.get("/health", headers={"X-Request-ID": custom_id})

    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_id


def test_404_uses_pure_error_envelope() -> None:
    custom_id = "req-404-check"
    response = client.get(
        "/api/does-not-exist",
        headers={"X-Request-ID": custom_id},
    )

    assert response.status_code == 404
    assert response.headers.get("X-Request-ID") == custom_id

    body = response.json()
    assert "detail" not in body
    assert body == {
        "error": {
            "code": "http_404",
            "message": "Not Found",
            "request_id": custom_id,
        }
    }


def test_422_validation_error_uses_pure_error_envelope() -> None:
    custom_id = "req-422-check"
    # POST /api/auth/login expects email + password; empty JSON triggers 422
    response = client.post(
        "/api/auth/login",
        json={},
        headers={"X-Request-ID": custom_id},
    )

    assert response.status_code == 422
    assert response.headers.get("X-Request-ID") == custom_id

    body = response.json()
    assert "detail" not in body
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"] == custom_id
    assert "email" in body["error"]["message"]
    assert "password" in body["error"]["message"]
