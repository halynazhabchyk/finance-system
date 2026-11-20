"""HTTP metrics: route template labels, status codes, excluded paths, exposition format."""

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from shared.observability.metrics import install_metrics

SERVICE = "test-service"


def build_app() -> FastAPI:
    app = FastAPI()

    @app.get("/internal/items/{item_id}")
    def get_item(item_id: str):
        if item_id == "missing":
            raise HTTPException(status_code=404)
        return {"id": item_id}

    @app.get("/internal/boom")
    def boom():
        raise RuntimeError("unexpected")

    @app.get("/internal/health")
    def health():
        return {"status": "ok"}

    install_metrics(app, SERVICE)
    return app


@pytest.fixture
def client():
    return TestClient(build_app(), raise_server_exceptions=False)


def requests(route: str, status: str, method: str = "GET") -> float:
    value = REGISTRY.get_sample_value(
        "http_server_requests_total",
        {"service": SERVICE, "method": method, "route": route, "status": status},
    )
    return value or 0.0


def test_route_template_is_used_instead_of_the_id(client):
    before = requests("/internal/items/{item_id}", "200")

    client.get("/internal/items/a1")
    client.get("/internal/items/b2")

    assert requests("/internal/items/{item_id}", "200") == before + 2
    assert REGISTRY.get_sample_value(
        "http_server_requests_total", {"service": SERVICE, "method": "GET", "route": "/internal/items/a1", "status": "200"}
    ) is None


def test_client_errors_and_unhandled_exceptions_keep_their_status(client):
    before_404 = requests("/internal/items/{item_id}", "404")
    before_500 = requests("/internal/boom", "500")

    assert client.get("/internal/items/missing").status_code == 404
    assert client.get("/internal/boom").status_code == 500

    assert requests("/internal/items/{item_id}", "404") == before_404 + 1
    assert requests("/internal/boom", "500") == before_500 + 1


def test_latency_histogram_is_recorded(client):
    labels = {"service": SERVICE, "method": "GET", "route": "/internal/items/{item_id}", "status": "200"}
    before = REGISTRY.get_sample_value("http_server_request_duration_seconds_count", labels) or 0.0

    client.get("/internal/items/x")

    assert REGISTRY.get_sample_value("http_server_request_duration_seconds_count", labels) == before + 1
    assert REGISTRY.get_sample_value("http_server_request_duration_seconds_bucket", {**labels, "le": "10.0"}) >= 1


def test_health_and_metrics_are_not_counted(client):
    client.get("/internal/health")
    response = client.get("/internal/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert requests("/internal/health", "200") == 0
    assert 'route="/internal/metrics"' not in response.text


def test_unknown_paths_share_one_label(client):
    before = requests("unmatched", "404")

    client.get("/internal/nope/1")
    client.get("/internal/nope/2")

    assert requests("unmatched", "404") == before + 2
