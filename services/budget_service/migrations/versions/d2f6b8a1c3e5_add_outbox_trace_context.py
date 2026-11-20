"""add trace context to outbox events.

Revision ID: d2f6b8a1c3e5
Revises: c8e0a2b4d6f8
Create Date: 2026-11-20 19:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d2f6b8a1c3e5"
down_revision: Union[str, Sequence[str], None] = "c8e0a2b4d6f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # W3C trace context of the request that wrote the row; the publisher continues that trace.
    op.add_column("outbox_events", sa.Column("trace_context", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("outbox_events", "trace_context")
