from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from secureshare.models import ensure_utc

ShareChannel = Literal["EMAIL", "SECURE_LINK"]
ShareStatus = Literal["ACTIVE", "EXPIRED", "REVOKED"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email_address(value: str) -> str:
    normalized = value.strip().lower()
    if not _EMAIL_RE.match(normalized) or len(normalized) > 254:
        raise ValueError("Invalid email address format")
    return normalized


class CreateShareRequest(BaseModel):
    document_id: str = Field(min_length=1, max_length=120)
    recipient_email: str
    channel: ShareChannel
    ttl_hours: int | None = Field(default=None, ge=1, le=168)

    @field_validator("document_id")
    @classmethod
    def _clean_doc_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("document_id must not be blank")
        return cleaned

    @field_validator("recipient_email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        return validate_email_address(value)


class ShareSummaryResponse(BaseModel):
    id: str
    document_id: str
    document_title: str
    document_filename: str
    document_sha256: str
    created_by: str
    recipient_email: str
    channel: ShareChannel
    status: ShareStatus
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    revoked_by: str | None
    access_count: int

    @field_validator("created_at", "expires_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @field_validator("revoked_at", mode="before")
    @classmethod
    def _utc_opt_dt(cls, value: datetime | None) -> datetime | None:
        return ensure_utc(value) if value is not None else None


class ShareCreatedResponse(ShareSummaryResponse):
    share_url: str


class PublicShareInfoResponse(BaseModel):
    share_id: str
    document_title: str
    document_filename: str
    document_content_type: str
    masked_recipient: str
    channel: ShareChannel
    expires_at: datetime

    @field_validator("expires_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class RequestOtpResponse(BaseModel):
    share_id: str
    masked_recipient: str
    otp_expires_at: datetime

    @field_validator("otp_expires_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class VerifyOtpRequest(BaseModel):
    otp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class VerifyOtpResponse(BaseModel):
    download_grant: str
    expires_at: datetime
    filename: str

    @field_validator("expires_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class AuditEventResponse(BaseModel):
    id: int
    occurred_at: datetime
    actor_type: str
    actor_id: str
    action: str
    document_id: str | None
    share_id: str | None
    channel: str | None
    recipient_email: str | None
    ip_address: str | None
    detail: dict[str, Any]

    @field_validator("occurred_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class SimulatedEmailResponse(BaseModel):
    id: int
    share_id: str
    recipient_email: str
    kind: str
    subject: str
    body: str
    sent_at: datetime

    @field_validator("sent_at", mode="before")
    @classmethod
    def _utc_dt(cls, value: datetime) -> datetime:
        return ensure_utc(value)
