"""Writing events to the transactional outbox (published later by OutboxPublisher)."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.exc import SQLAlchemyError

from shared.messaging.tracing import current_trace_context

from app.core.config import get_settings
from app.models import OutboxEvent
from app.models.outbox_event import OUTBOX_PENDING

logger = logging.getLogger(__name__)


class SimulatedOutboxError(SQLAlchemyError):
    """Controlled failure used to demonstrate outbox atomicity (lab scenario)."""


def outbox_failure_simulated() -> bool:
    return get_settings().outbox_simulate_failure


def add_outbox_event(db, event: dict) -> OutboxEvent:
    """Stage an outbox row in the caller's transaction (no commit here)."""
    if outbox_failure_simulated():
        logger.warning(
            "OUTBOX_SIMULATE_FAILURE is enabled; failing outbox write for %s (%s).",
            event["event_id"],
            event["event_type"],
        )
        raise SimulatedOutboxError("Simulated outbox write failure.")
    saga_id = event.get("saga_id")
    item = OutboxEvent(
        id=uuid.UUID(event["event_id"]),
        aggregate_type=event["aggregate_type"],
        aggregate_id=uuid.UUID(event["aggregate_id"]),
        event_type=event["event_type"],
        payload=event,
        status=OUTBOX_PENDING,
        saga_id=uuid.UUID(saga_id) if saga_id else None,
        trace_context=current_trace_context() or None,
    )
    db.add(item)
    return item
