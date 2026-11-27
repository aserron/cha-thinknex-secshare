from __future__ import annotations

import json
from typing import Any

from fastapi import Request
from sqlmodel import Session

from secureshare.models import AuditEvent, utc_now
from secureshare.schemas import AuditEventResponse


def extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


def record_audit_event(
    session: Session,
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    document_id: str | None = None,
    share_id: str | None = None,
    channel: str | None = None,
    recipient_email: str | None = None,
    ip_address: str | None = None,
    detail: dict[str, Any] | None = None,
    commit: bool = True,
) -> AuditEvent:
    event = AuditEvent(
        occurred_at=utc_now(),
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        document_id=document_id,
        share_id=share_id,
        channel=channel,
        recipient_email=recipient_email,
        ip_address=ip_address,
        detail_json=json.dumps(detail or {}, ensure_ascii=False, sort_keys=True),
    )
    session.add(event)
    if commit:
        session.commit()
        session.refresh(event)
    return event


def to_audit_response(event: AuditEvent) -> AuditEventResponse:
    try:
        parsed_detail = json.loads(event.detail_json) if event.detail_json else {}
    except ValueError:
        parsed_detail = {}
    return AuditEventResponse(
        id=event.id or 0,
        occurred_at=event.occurred_at,
        actor_type=event.actor_type,
        actor_id=event.actor_id,
        action=event.action,
        document_id=event.document_id,
        share_id=event.share_id,
        channel=event.channel,
        recipient_email=event.recipient_email,
        ip_address=event.ip_address,
        detail=parsed_detail,
    )
