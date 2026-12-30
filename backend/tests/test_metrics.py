"""API tests for Prometheus /metrics exposition and low-cardinality labels."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    # Generate one health request so counter + histogram have a sample
    res = client.get("/health")
    assert res.status_code == 200

    # Scrape /metrics
    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    assert "text/plain" in metrics_res.headers.get("content-type", "")

    body = metrics_res.text
    assert "twiggy_http_requests_total" in body
    assert "twiggy_http_request_duration_seconds_bucket" in body
    assert 'path="/health"' in body
