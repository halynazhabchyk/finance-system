"""Distributed tracing with OpenTelemetry (W3C traceparent), exported over OTLP to Jaeger.

Traefik starts the trace; each service continues it from the traceparent header, the httpx
client passes it on to User Service, and shared.messaging carries it through RabbitMQ.
Without OTEL_EXPORTER_OTLP_ENDPOINT spans are still created (logs keep their trace ids)
but nothing is exported.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

EXCLUDED_URLS = "internal/health,internal/metrics"


def configure_tracing(service: str) -> None:
    """Once per process: tracer provider for ``service`` and instrumented httpx clients."""
    if isinstance(trace.get_tracer_provider(), TracerProvider):
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    _instrument_httpx()


def _instrument_httpx() -> None:
    """Outgoing httpx calls carry traceparent (User Service client); skipped where httpx is not installed."""
    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    except ImportError:
        return
    HTTPXClientInstrumentor().instrument()


def instrument_app(app: FastAPI) -> None:
    """Server spans for every request except health checks and the metrics endpoint."""
    FastAPIInstrumentor.instrument_app(app, excluded_urls=EXCLUDED_URLS)
