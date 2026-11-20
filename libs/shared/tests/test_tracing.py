"""Trace ids in JSON logs, HTTP requests and RabbitMQ messages (W3C traceparent)."""

import io
import json
import logging
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry import trace

from shared.log import JsonFormatter
from shared.messaging import consumer as consumer_module
from shared.messaging import publisher as publisher_module
from shared.messaging import retry as retry_module
from shared.messaging.consumer import EventConsumer
from shared.observability.request_log import install_request_log
from shared.observability.tracing import instrument_app

tracer = trace.get_tracer("tests")
TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
INCOMING = f"00-{TRACE_ID}-00f067aa0ba902b7-01"


def capture(logger_name: str) -> tuple[logging.Logger, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("test-service"))
    logger = logging.getLogger(logger_name)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger, stream


def lines(stream: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_log_line_is_json_with_trace_and_span_ids(spans):
    logger, stream = capture("tests.json")

    with tracer.start_as_current_span("operation") as span:
        logger.info("budget %s created", "b-1")
        context = span.get_span_context()

    entry = lines(stream)[0]
    assert entry["message"] == "budget b-1 created"
    assert entry["service"] == "test-service" and entry["level"] == "INFO"
    assert entry["trace_id"] == format(context.trace_id, "032x")
    assert entry["span_id"] == format(context.span_id, "016x")


def test_log_line_outside_a_span_has_no_trace_id():
    logger, stream = capture("tests.plain")

    try:
        raise ValueError("boom")
    except ValueError:
        logger.exception("failed")

    entry = lines(stream)[0]
    assert "trace_id" not in entry
    assert "ValueError: boom" in entry["exception"]


def test_request_continues_incoming_traceparent_and_logs_its_trace_id(spans):
    app = FastAPI()

    @app.get("/internal/items")
    def items():
        return []

    install_request_log(app)
    instrument_app(app)
    _, stream = capture("http.request")

    response = TestClient(app).get("/internal/items", headers={"traceparent": INCOMING})

    assert response.status_code == 200
    request_line = [entry for entry in lines(stream) if entry["message"].startswith("request_completed")][-1]
    assert request_line["trace_id"] == TRACE_ID
    assert "status=200" in request_line["message"]
    assert {format(span.context.trace_id, "032x") for span in spans.get_finished_spans()} == {TRACE_ID}


class FakeChannel:
    def __init__(self):
        self.published = []

    def confirm_delivery(self):
        pass

    def exchange_declare(self, **kwargs):
        pass

    def basic_publish(self, **kwargs):
        self.published.append(kwargs)
        return True

    @property
    def is_open(self):
        return True

    def close(self):
        pass


def test_publish_puts_traceparent_into_amqp_headers(spans, monkeypatch):
    channel = FakeChannel()
    monkeypatch.setattr(publisher_module, "publisher_connection", lambda: SimpleNamespace(channel=lambda: channel))

    with tracer.start_as_current_span("request") as span:
        publisher_module.publish_event({"event_id": "e-1", "event_type": "ExpenseCreated"})
        trace_id = format(span.get_span_context().trace_id, "032x")

    headers = channel.published[0]["properties"].headers
    assert headers["traceparent"].split("-")[1] == trace_id
    assert b"traceparent" not in channel.published[0]["body"]  # the event body is unchanged


def test_consumer_continues_the_trace_from_message_headers(spans):
    seen = {}

    def handler(event):
        seen["trace_id"] = format(trace.get_current_span().get_span_context().trace_id, "032x")

    consumer = EventConsumer("q", ["ExpenseCreated"], handler, use_retry_topology=False)
    channel = SimpleNamespace(basic_ack=lambda delivery_tag: None)
    properties = SimpleNamespace(type="ExpenseCreated", headers={"traceparent": INCOMING})

    consumer._handle_simple(channel, SimpleNamespace(delivery_tag=1), properties, b'{"event_id": "e-1", "event_type": "ExpenseCreated"}')

    assert seen["trace_id"] == TRACE_ID
    consumer_span = spans.get_finished_spans()[-1]
    assert consumer_span.name == "ExpenseCreated process"
    assert consumer_span.kind == trace.SpanKind.CONSUMER


def test_dead_letter_keeps_the_trace_headers():
    channel = FakeChannel()
    topology = SimpleNamespace(dlq_exchange="finance.events.dlx", dlq_name="q.dlq")
    properties = SimpleNamespace(content_type="application/json", message_id="e-1", type="ExpenseCreated",
                                 headers={"traceparent": INCOMING, "x-delivery-attempt": 2})

    retry_module.publish_dead_letter(channel, topology, b"{}", properties, "ExpenseCreated")

    headers = channel.published[0]["properties"].headers
    assert headers["traceparent"] == INCOMING
    assert headers["x-dead-letter-reason"] == "processing_failed"


def test_messages_without_traceparent_still_work(spans):
    seen = []
    consumer = EventConsumer("q", ["ExpenseCreated"], seen.append, use_retry_topology=False)
    channel = SimpleNamespace(basic_ack=lambda delivery_tag: seen.append("ack"))

    consumer._handle_simple(channel, SimpleNamespace(delivery_tag=1), SimpleNamespace(type="ExpenseCreated", headers=None),
                            b'{"event_id": "e-1", "event_type": "ExpenseCreated"}')

    assert seen[-1] == "ack" and seen[0]["event_id"] == "e-1"
