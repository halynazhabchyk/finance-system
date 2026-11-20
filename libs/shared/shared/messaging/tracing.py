"""Trace context through RabbitMQ: W3C traceparent in AMQP headers, never in the event body.

The event format stays unchanged (backward compatible); a message without the header
simply starts a new trace on the consumer side.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind

tracer = trace.get_tracer("shared.messaging")


@contextmanager
def publish_span(exchange: str, event_type: str) -> Iterator[dict[str, str]]:
    """Producer span; yields AMQP headers carrying its context."""
    with tracer.start_as_current_span(
        f"{event_type} publish",
        kind=SpanKind.PRODUCER,
        attributes={"messaging.system": "rabbitmq", "messaging.destination.name": exchange, "messaging.event_type": event_type},
    ):
        headers: dict[str, str] = {}
        propagate.inject(headers)
        yield headers


@contextmanager
def consume_span(headers: Mapping[str, Any] | None, queue: str, event_type: str) -> Iterator[None]:
    """Consumer span continuing the trace of the publisher (if the message carries it)."""
    carrier = {key: value for key, value in (headers or {}).items() if isinstance(value, str)}
    with tracer.start_as_current_span(
        f"{event_type} process",
        context=propagate.extract(carrier),
        kind=SpanKind.CONSUMER,
        attributes={"messaging.system": "rabbitmq", "messaging.source.name": queue, "messaging.event_type": event_type},
    ):
        yield


def current_trace_context() -> dict[str, str]:
    """Serializable context of the current span (stored with an outbox row)."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier
