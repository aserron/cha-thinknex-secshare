from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Engine
from sqlmodel import Session, select

from secureshare.audit import extract_client_ip, record_audit_event
from secureshare.config import Settings
from secureshare.email_service import queue_otp_email
from secureshare.models import Share, ensure_utc, utc_now
from secureshare.routers.internal import (
    get_engine,
    get_session,
    get_settings,
    get_upstream_client,
)
from secureshare.schemas import (
    PublicShareInfoResponse,
    RequestOtpResponse,
    VerifyOtpRequest,
    VerifyOtpResponse,
)
from secureshare.security import (
    generate_otp_code,
    hash_capability_token,
    hash_otp_code,
    issue_download_grant,
    mask_email,
    verify_digest,
    verify_download_grant,
)
from secureshare.upstream_client import (
    UpstreamDocumentClient,
    UpstreamDocumentNotFoundError,
    UpstreamUnavailableError,
)

router = APIRouter(prefix="/api/v1/public/shares", tags=["public"])


def _resolve_active_share(
    token: str,
    request: Request,
    settings: Settings,
    session: Session,
    operation: str,
) -> Share:
    client_ip = extract_client_ip(request)
    token_hash = hash_capability_token(settings.token_pepper, token)
    share = session.exec(select(Share).where(Share.token_hash == token_hash)).first()

    if share is None:
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id="anonymous",
            action="ACCESS_DENIED",
            ip_address=client_ip,
            detail={"operation": operation, "reason": "INVALID_TOKEN"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared link is invalid or does not exist",
        )

    if share.revoked_at is not None:
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id="anonymous",
            action="ACCESS_DENIED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={"operation": operation, "reason": "SHARE_REVOKED"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Shared link has been revoked",
        )

    if ensure_utc(share.expires_at) <= utc_now():
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id="anonymous",
            action="ACCESS_DENIED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={"operation": operation, "reason": "SHARE_EXPIRED"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Shared link has expired",
        )

    return share


@router.get("/{token}", response_model=PublicShareInfoResponse)
def inspect_public_share(
    token: str,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_session)],
) -> PublicShareInfoResponse:
    share = _resolve_active_share(token, request, settings, session, operation="INSPECT_SHARE")
    return PublicShareInfoResponse(
        share_id=share.id,
        document_title=share.document_title,
        document_filename=share.document_filename,
        document_content_type=share.document_content_type,
        masked_recipient=mask_email(share.recipient_email),
        channel=share.channel,  # type: ignore[arg-type]
        expires_at=share.expires_at,
    )


@router.post("/{token}/request-otp", response_model=RequestOtpResponse)
def request_share_otp(
    token: str,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_session)],
) -> RequestOtpResponse:
    share = _resolve_active_share(token, request, settings, session, operation="REQUEST_OTP")
    otp_code = generate_otp_code()
    otp_expires_at = utc_now() + timedelta(minutes=settings.otp_ttl_minutes)

    share.otp_hash = hash_otp_code(settings.token_pepper, share.id, otp_code)
    share.otp_expires_at = otp_expires_at
    share.otp_attempts = 0
    session.add(share)

    queue_otp_email(
        session,
        share_id=share.id,
        recipient_email=share.recipient_email,
        document_title=share.document_title,
        otp_code=otp_code,
        otp_expires_at=otp_expires_at,
    )

    masked = mask_email(share.recipient_email)
    record_audit_event(
        session,
        actor_type="VISITOR",
        actor_id=masked,
        action="OTP_SENT",
        document_id=share.document_id,
        share_id=share.id,
        channel=share.channel,
        recipient_email=share.recipient_email,
        ip_address=extract_client_ip(request),
        detail={"otp_expires_at": otp_expires_at.isoformat()},
        commit=True,
    )

    return RequestOtpResponse(
        share_id=share.id,
        masked_recipient=masked,
        otp_expires_at=otp_expires_at,
    )


@router.post("/{token}/verify-otp", response_model=VerifyOtpResponse)
def verify_share_otp(
    token: str,
    payload: VerifyOtpRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_session)],
) -> VerifyOtpResponse:
    share = _resolve_active_share(token, request, settings, session, operation="VERIFY_OTP")
    client_ip = extract_client_ip(request)
    masked = mask_email(share.recipient_email)

    if share.otp_attempts >= settings.otp_max_attempts:
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id=masked,
            action="OTP_FAILED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={"reason": "OTP_MAX_ATTEMPTS_EXCEEDED"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded; request a new code",
        )

    if (
        share.otp_hash is None
        or share.otp_expires_at is None
        or ensure_utc(share.otp_expires_at) <= utc_now()
    ):
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id=masked,
            action="OTP_FAILED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={"reason": "OTP_MISSING_OR_EXPIRED"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="OTP has not been requested or has expired",
        )

    candidate_hash = hash_otp_code(settings.token_pepper, share.id, payload.otp_code)
    if not verify_digest(candidate_hash, share.otp_hash):
        share.otp_attempts += 1
        exhausted = share.otp_attempts >= settings.otp_max_attempts
        if exhausted:
            share.otp_hash = None
            share.otp_expires_at = None
        session.add(share)
        record_audit_event(
            session,
            actor_type="VISITOR",
            actor_id=masked,
            action="OTP_FAILED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={
                "reason": "OTP_MAX_ATTEMPTS_EXCEEDED" if exhausted else "INVALID_OTP",
                "attempts": share.otp_attempts,
            },
            commit=True,
        )
        if exhausted:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP verification attempts exceeded; request a new code",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP verification code",
        )

    share.otp_hash = None
    share.otp_expires_at = None
    share.otp_attempts = 0
    session.add(share)

    grant, grant_exp = issue_download_grant(
        settings.token_pepper,
        share.id,
        share.recipient_email,
        settings.download_grant_ttl_minutes,
    )
    record_audit_event(
        session,
        actor_type="RECIPIENT",
        actor_id=share.recipient_email,
        action="OTP_VERIFIED",
        document_id=share.document_id,
        share_id=share.id,
        channel=share.channel,
        recipient_email=share.recipient_email,
        ip_address=client_ip,
        detail={"grant_expires_at": grant_exp.isoformat()},
        commit=True,
    )

    return VerifyOtpResponse(
        download_grant=grant,
        expires_at=grant_exp,
        filename=share.document_filename,
    )


@dataclass(frozen=True)
class _AuthorizedDownloadTarget:
    share_id: str
    document_id: str
    document_filename: str
    channel: str
    recipient_email: str
    verified_recipient: str


def _authorize_download_sync(
    engine: Engine,
    *,
    token: str,
    request: Request,
    settings: Settings,
    authorization: str | None,
) -> _AuthorizedDownloadTarget:
    client_ip = extract_client_ip(request)
    with Session(engine) as session:
        share = _resolve_active_share(
            token,
            request,
            settings,
            session,
            operation="DOWNLOAD_DOCUMENT",
        )

        bearer_token = ""
        if authorization and authorization.lower().startswith("bearer "):
            bearer_token = authorization[7:].strip()

        verified_recipient = (
            verify_download_grant(settings.token_pepper, bearer_token, share.id)
            if bearer_token
            else None
        )
        if verified_recipient is None:
            record_audit_event(
                session,
                actor_type="VISITOR",
                actor_id="anonymous",
                action="ACCESS_DENIED",
                document_id=share.document_id,
                share_id=share.id,
                channel=share.channel,
                recipient_email=share.recipient_email,
                ip_address=client_ip,
                detail={"operation": "DOWNLOAD_DOCUMENT", "reason": "INVALID_OR_EXPIRED_GRANT"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid OTP verification grant is required to download this document",
            )

        return _AuthorizedDownloadTarget(
            share_id=share.id,
            document_id=share.document_id,
            document_filename=share.document_filename,
            channel=share.channel,
            recipient_email=share.recipient_email,
            verified_recipient=verified_recipient,
        )


def _audit_download_upstream_error_sync(
    engine: Engine,
    *,
    target: _AuthorizedDownloadTarget,
    client_ip: str | None,
    reason: str,
) -> None:
    with Session(engine) as session:
        record_audit_event(
            session,
            actor_type="RECIPIENT",
            actor_id=target.verified_recipient,
            action="UPSTREAM_ERROR",
            document_id=target.document_id,
            share_id=target.share_id,
            channel=target.channel,
            recipient_email=target.recipient_email,
            ip_address=client_ip,
            detail={"operation": "DOWNLOAD_DOCUMENT", "reason": reason},
            commit=True,
        )


def _finalize_download_sync(
    engine: Engine,
    *,
    target: _AuthorizedDownloadTarget,
    size_bytes: int,
    client_ip: str | None,
) -> None:
    with Session(engine) as session:
        share = session.get(Share, target.share_id)
        if (
            share is None
            or share.revoked_at is not None
            or ensure_utc(share.expires_at) <= utc_now()
        ):
            reason = (
                "SHARE_REVOKED" if (share and share.revoked_at is not None) else "SHARE_EXPIRED"
            )
            record_audit_event(
                session,
                actor_type="RECIPIENT",
                actor_id=target.verified_recipient,
                action="ACCESS_DENIED",
                document_id=target.document_id,
                share_id=target.share_id,
                channel=target.channel,
                recipient_email=target.recipient_email,
                ip_address=client_ip,
                detail={"operation": "DOWNLOAD_DOCUMENT", "reason": reason},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Shared link is no longer active",
            )

        share.access_count += 1
        session.add(share)
        record_audit_event(
            session,
            actor_type="RECIPIENT",
            actor_id=target.verified_recipient,
            action="DOCUMENT_ACCESSED",
            document_id=share.document_id,
            share_id=share.id,
            channel=share.channel,
            recipient_email=share.recipient_email,
            ip_address=client_ip,
            detail={"access_count": share.access_count, "size_bytes": size_bytes},
            commit=True,
        )


@router.get("/{token}/download")
async def download_shared_document(
    token: str,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_engine)],
    upstream: Annotated[UpstreamDocumentClient, Depends(get_upstream_client)],
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    client_ip = extract_client_ip(request)
    target = await run_in_threadpool(
        _authorize_download_sync,
        engine,
        token=token,
        request=request,
        settings=settings,
        authorization=authorization,
    )

    try:
        content_bytes, content_type = await upstream.fetch_document_bytes(target.document_id)
    except UpstreamDocumentNotFoundError as exc:
        await run_in_threadpool(
            _audit_download_upstream_error_sync,
            engine,
            target=target,
            client_ip=client_ip,
            reason="DOCUMENT_NOT_FOUND",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document is no longer available in upstream system",
        ) from exc
    except UpstreamUnavailableError as exc:
        await run_in_threadpool(
            _audit_download_upstream_error_sync,
            engine,
            target=target,
            client_ip=client_ip,
            reason="UPSTREAM_UNAVAILABLE",
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream document system is temporarily unavailable",
        ) from exc

    await run_in_threadpool(
        _finalize_download_sync,
        engine,
        target=target,
        size_bytes=len(content_bytes),
        client_ip=client_ip,
    )

    return Response(
        content=content_bytes,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{target.document_filename}"',
            "Cache-Control": "no-store",
        },
    )
