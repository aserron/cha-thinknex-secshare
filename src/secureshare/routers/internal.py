from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from secureshare.audit import extract_client_ip, record_audit_event, to_audit_response
from secureshare.config import Settings
from secureshare.email_service import queue_share_invitation_email
from secureshare.models import AuditEvent, Share, ensure_utc, utc_now
from secureshare.schemas import (
    AuditEventResponse,
    CreateShareRequest,
    ShareCreatedResponse,
    ShareStatus,
    ShareSummaryResponse,
)
from secureshare.security import (
    generate_capability_token,
    hash_capability_token,
    verify_basic_credentials,
)
from secureshare.upstream_client import (
    UpstreamDocumentClient,
    UpstreamDocumentMetadata,
    UpstreamDocumentNotFoundError,
    UpstreamUnavailableError,
)

router = APIRouter(prefix="/api/v1", tags=["internal"])
basic_security = HTTPBasic()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_session(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


def get_upstream_client(request: Request) -> UpstreamDocumentClient:
    return request.app.state.upstream_client


def require_operator(
    credentials: Annotated[HTTPBasicCredentials, Depends(basic_security)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    operator = verify_basic_credentials(credentials, settings.parsed_internal_users)
    if operator is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid operator credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return operator


def compute_share_status(share: Share) -> ShareStatus:
    if share.revoked_at is not None:
        return "REVOKED"
    if ensure_utc(share.expires_at) <= utc_now():
        return "EXPIRED"
    return "ACTIVE"


def to_share_summary(share: Share) -> ShareSummaryResponse:
    return ShareSummaryResponse(
        id=share.id,
        document_id=share.document_id,
        document_title=share.document_title,
        document_filename=share.document_filename,
        document_sha256=share.document_sha256,
        created_by=share.created_by,
        recipient_email=share.recipient_email,
        channel=share.channel,  # type: ignore[arg-type]
        status=compute_share_status(share),
        created_at=share.created_at,
        expires_at=share.expires_at,
        revoked_at=share.revoked_at,
        revoked_by=share.revoked_by,
        access_count=share.access_count,
    )


@router.get("/me")
def get_current_operator(
    operator: Annotated[str, Depends(require_operator)],
) -> dict[str, str]:
    return {"operator": operator}


def _audit_upstream_error_sync(
    engine: Engine,
    *,
    operator: str,
    operation: str,
    reason: str,
    client_ip: str | None,
    document_id: str | None = None,
    channel: str | None = None,
    recipient_email: str | None = None,
) -> None:
    with Session(engine) as session:
        record_audit_event(
            session,
            actor_type="OPERATOR",
            actor_id=operator,
            action="UPSTREAM_ERROR",
            document_id=document_id,
            channel=channel,
            recipient_email=recipient_email,
            ip_address=client_ip,
            detail={"operation": operation, "reason": reason},
            commit=True,
        )


def _persist_share_sync(
    engine: Engine,
    *,
    settings: Settings,
    operator: str,
    payload: CreateShareRequest,
    doc_meta: UpstreamDocumentMetadata,
    client_ip: str | None,
) -> ShareCreatedResponse:
    now = utc_now()
    ttl_hours = payload.ttl_hours if payload.ttl_hours is not None else settings.share_ttl_hours
    expires_at = now + timedelta(hours=ttl_hours)

    raw_token = generate_capability_token()
    token_hash = hash_capability_token(settings.token_pepper, raw_token)
    share_url = f"{settings.public_base_url.rstrip('/')}/s/{raw_token}"

    with Session(engine) as session:
        share = Share(
            document_id=doc_meta.id,
            document_title=doc_meta.title,
            document_filename=doc_meta.filename,
            document_content_type=doc_meta.content_type,
            document_sha256=doc_meta.sha256,
            created_by=operator,
            recipient_email=payload.recipient_email,
            channel=payload.channel,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
        )
        session.add(share)
        session.flush()

        if payload.channel == "EMAIL":
            queue_share_invitation_email(
                session,
                share_id=share.id,
                recipient_email=share.recipient_email,
                sender_email=operator,
                document_title=share.document_title,
                share_url=share_url,
                expires_at=expires_at,
            )

        record_audit_event(
            session,
            actor_type="OPERATOR",
            actor_id=operator,
            action="DOCUMENT_SHARED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={
                "document_sha256": share.document_sha256,
                "expires_at": expires_at.isoformat(),
                "ttl_hours": ttl_hours,
            },
            commit=True,
        )
        session.refresh(share)
        summary = to_share_summary(share)

    return ShareCreatedResponse(**summary.model_dump(), share_url=share_url)


@router.get("/documents", response_model=list[UpstreamDocumentMetadata])
async def list_upstream_documents(
    request: Request,
    operator: Annotated[str, Depends(require_operator)],
    engine: Annotated[Engine, Depends(get_engine)],
    upstream: Annotated[UpstreamDocumentClient, Depends(get_upstream_client)],
) -> list[UpstreamDocumentMetadata]:
    try:
        return await upstream.list_documents()
    except UpstreamUnavailableError as exc:
        await run_in_threadpool(
            _audit_upstream_error_sync,
            engine,
            operator=operator,
            operation="LIST_DOCUMENTS",
            reason="UPSTREAM_UNAVAILABLE",
            client_ip=extract_client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream document system is temporarily unavailable",
        ) from exc


@router.get("/documents/{document_id}", response_model=UpstreamDocumentMetadata)
async def get_upstream_document(
    document_id: str,
    request: Request,
    operator: Annotated[str, Depends(require_operator)],
    engine: Annotated[Engine, Depends(get_engine)],
    upstream: Annotated[UpstreamDocumentClient, Depends(get_upstream_client)],
) -> UpstreamDocumentMetadata:
    client_ip = extract_client_ip(request)
    try:
        return await upstream.get_document_metadata(document_id)
    except UpstreamDocumentNotFoundError as exc:
        await run_in_threadpool(
            _audit_upstream_error_sync,
            engine,
            operator=operator,
            operation="GET_DOCUMENT",
            reason="DOCUMENT_NOT_FOUND",
            client_ip=client_ip,
            document_id=document_id,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found in upstream system",
        ) from exc
    except UpstreamUnavailableError as exc:
        await run_in_threadpool(
            _audit_upstream_error_sync,
            engine,
            operator=operator,
            operation="GET_DOCUMENT",
            reason="UPSTREAM_UNAVAILABLE",
            client_ip=client_ip,
            document_id=document_id,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream document system is temporarily unavailable",
        ) from exc


@router.post("/shares", response_model=ShareCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_share(
    payload: CreateShareRequest,
    request: Request,
    operator: Annotated[str, Depends(require_operator)],
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_engine)],
    upstream: Annotated[UpstreamDocumentClient, Depends(get_upstream_client)],
) -> ShareCreatedResponse:
    client_ip = extract_client_ip(request)
    try:
        doc_meta = await upstream.get_document_metadata(payload.document_id)
    except UpstreamDocumentNotFoundError as exc:
        await run_in_threadpool(
            _audit_upstream_error_sync,
            engine,
            operator=operator,
            operation="CREATE_SHARE",
            reason="DOCUMENT_NOT_FOUND",
            client_ip=client_ip,
            document_id=payload.document_id,
            channel=payload.channel,
            recipient_email=payload.recipient_email,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found in upstream system",
        ) from exc
    except UpstreamUnavailableError as exc:
        await run_in_threadpool(
            _audit_upstream_error_sync,
            engine,
            operator=operator,
            operation="CREATE_SHARE",
            reason="UPSTREAM_UNAVAILABLE",
            client_ip=client_ip,
            document_id=payload.document_id,
            channel=payload.channel,
            recipient_email=payload.recipient_email,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream document system is temporarily unavailable",
        ) from exc

    return await run_in_threadpool(
        _persist_share_sync,
        engine,
        settings=settings,
        operator=operator,
        payload=payload,
        doc_meta=doc_meta,
        client_ip=client_ip,
    )


@router.get("/shares", response_model=list[ShareSummaryResponse])
def list_shares(
    _: Annotated[str, Depends(require_operator)],
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[ShareSummaryResponse]:
    stmt = select(Share).order_by(col(Share.created_at).desc(), col(Share.id).desc()).limit(limit)
    rows = session.exec(stmt).all()
    return [to_share_summary(row) for row in rows]


@router.post("/shares/{share_id}/revoke", response_model=ShareSummaryResponse)
def revoke_share(
    share_id: str,
    request: Request,
    operator: Annotated[str, Depends(require_operator)],
    session: Annotated[Session, Depends(get_session)],
) -> ShareSummaryResponse:
    share = session.get(Share, share_id)
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found")

    if share.revoked_at is None:
        share.revoked_at = utc_now()
        share.revoked_by = operator
        share.otp_hash = None
        share.otp_expires_at = None
        session.add(share)
        record_audit_event(
            session,
            actor_type="OPERATOR",
            actor_id=operator,
            action="SHARE_REVOKED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=extract_client_ip(request),
            detail={"revoked_by": operator},
            commit=True,
        )
        session.refresh(share)

    return to_share_summary(share)


@router.get("/audit", response_model=list[AuditEventResponse])
def query_audit_events(
    _: Annotated[str, Depends(require_operator)],
    session: Annotated[Session, Depends(get_session)],
    document_id: str | None = None,
    actor_id: str | None = None,
    channel: str | None = None,
    action: str | None = None,
    share_id: str | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditEventResponse]:
    stmt = select(AuditEvent)
    if document_id:
        stmt = stmt.where(AuditEvent.document_id == document_id)
    if actor_id:
        stmt = stmt.where(AuditEvent.actor_id == actor_id.strip().lower())
    if channel:
        stmt = stmt.where(AuditEvent.channel == channel.strip().upper())
    if action:
        stmt = stmt.where(AuditEvent.action == action.strip().upper())
    if share_id:
        stmt = stmt.where(AuditEvent.share_id == share_id)
    if from_date is not None:
        stmt = stmt.where(AuditEvent.occurred_at >= ensure_utc(from_date))
    if to_date is not None:
        stmt = stmt.where(AuditEvent.occurred_at <= ensure_utc(to_date))

    stmt = stmt.order_by(col(AuditEvent.id).desc()).limit(limit)
    rows = session.exec(stmt).all()
    return [to_audit_response(row) for row in rows]
