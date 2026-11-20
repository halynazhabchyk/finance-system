"""Structured (JSON) logging for every service, with OpenTelemetry trace and span ids.

One record = one JSON line, so Loki can parse it and a trace_id leads from a log line to
the trace in Jaeger. Ids are taken from the span that is current when the record is created.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import TextIO

from opentelemetry import trace


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "message": record.getMessage(),
        }
        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            entry["trace_id"] = format(span_context.trace_id, "032x")
            entry["span_id"] = format(span_context.span_id, "016x")
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(service: str | None = None, stream: TextIO | None = None) -> None:
    """Root handler with JSON lines at INFO; ``stream`` defaults to stderr (MCP stdio uses stdout)."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, "finance_json", False)]:
        root.removeHandler(handler)
    handler = logging.StreamHandler(stream)
    handler.finance_json = True  # type: ignore[attr-defined]
    handler.setFormatter(JsonFormatter(service or os.getenv("SERVICE_NAME", "unknown")))
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    # Uvicorn logs go through the same JSON handler; its access log is replaced by the request log
    # of shared.observability (that one has the trace id).
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    # Per-channel/per-request INFO lines of these libraries duplicate the spans; warnings stay visible.
    for name in ("pika", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
