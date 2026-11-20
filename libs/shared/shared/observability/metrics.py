"""HTTP metrics of a FastAPI service for Prometheus: latency histogram and request counter.

Labels: service, method, route (the route template, e.g. /internal/budgets/{budget_id},
so ids do not create new series) and status. Latency percentiles (p50/p95/p99) are
computed in Prometheus with histogram_quantile(); throughput and error rate come from
the counter. The endpoint /internal/metrics is scraped inside the Docker network only.
"""

from __future__ import annotations

import time

from fastapi import FastAPI
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

METRICS_PATH = "/internal/metrics"
EXCLUDED_PATHS = frozenset({METRICS_PATH, "/internal/health"})
UNMATCHED_ROUTE = "unmatched"
LABELS = ("service", "method", "route", "status")

REQUEST_DURATION = Histogram(
    "http_server_request_duration_seconds",
    "Duration of HTTP requests handled by the service.",
    LABELS,
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
REQUESTS = Counter(
    "http_server_requests_total",
    "HTTP requests handled by the service.",
    LABELS,
)


class MetricsMiddleware:
    """Pure ASGI middleware: measures every HTTP request, including unhandled exceptions (status 500)."""

    def __init__(self, app: ASGIApp, service: str) -> None:
        self.app = app
        self.service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in EXCLUDED_PATHS:
            await self.app(scope, receive, send)
            return

        status = 500
        started = time.perf_counter()

        async def send_with_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_with_status)
        finally:
            labels = (self.service, scope["method"], _route_template(scope), str(status))
            REQUEST_DURATION.labels(*labels).observe(time.perf_counter() - started)
            REQUESTS.labels(*labels).inc()


def _route_template(scope: Scope) -> str:
    route = scope.get("route")
    return getattr(route, "path", None) or UNMATCHED_ROUTE


async def metrics_endpoint(_: Request) -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def install_metrics(app: FastAPI, service: str) -> None:
    """Call before install_cors, so CORS stays the outermost middleware."""
    app.add_middleware(MetricsMiddleware, service=service)
    app.add_route(METRICS_PATH, metrics_endpoint, include_in_schema=False)
