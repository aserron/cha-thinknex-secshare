from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class Share(SQLModel, table=True):
    __tablename__ = "shares"

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    document_id: str = Field(index=True)
    document_title: str
    document_filename: str
    document_content_type: str
    document_sha256: str

    created_by: str = Field(index=True)
    recipient_email: str = Field(index=True)
    channel: str = Field(index=True)

    token_hash: str = Field(unique=True, index=True)
    otp_hash: str | None = Field(default=None)
    otp_expires_at: datetime | None = Field(default=None)
    otp_attempts: int = Field(default=0)

    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(index=True)
    revoked_at: datetime | None = Field(default=None)
    revoked_by: str | None = Field(default=None)
    access_count: int = Field(default=0)


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_events"

    id: int | None = Field(default=None, primary_key=True)
    occurred_at: datetime = Field(default_factory=utc_now, index=True)
    actor_type: str
    actor_id: str = Field(index=True)
    action: str = Field(index=True)

    document_id: str | None = Field(default=None, index=True)
    share_id: str | None = Field(default=None, foreign_key="shares.id", index=True)
    channel: str | None = Field(default=None, index=True)
    recipient_email: str | None = Field(default=None)
    ip_address: str | None = Field(default=None)
    detail_json: str = Field(default="{}")


class SimulatedEmail(SQLModel, table=True):
    __tablename__ = "simulated_emails"

    id: int | None = Field(default=None, primary_key=True)
    share_id: str = Field(foreign_key="shares.id", index=True)
    recipient_email: str = Field(index=True)
    kind: str
    subject: str
    body: str
    sent_at: datetime = Field(default_factory=utc_now, index=True)
