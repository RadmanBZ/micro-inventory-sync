from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


class ProcessedMessage(SQLModel, table=True):
    """
    Idempotency ledger for inbound Meta webhook messages.

    Meta retries webhook deliveries that are not acknowledged in time, so the same
    message ``mid`` can arrive more than once. Inserting the ``mid`` as a primary
    key in the same transaction as the chat-log update makes processing exactly-once.
    """

    __tablename__ = "processed_messages"

    message_id: str = Field(primary_key=True, max_length=255)
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        nullable=False,
    )
