from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, col, select

from secureshare.config import Settings
from secureshare.models import SimulatedEmail
from secureshare.routers.internal import get_session, get_settings
from secureshare.schemas import SimulatedEmailResponse

router = APIRouter(prefix="/api/v1/dev", tags=["dev-simulation"])


@router.get("/outbox", response_model=list[SimulatedEmailResponse])
def list_simulated_emails(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_session)],
    share_id: str | None = None,
    recipient_email: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[SimulatedEmailResponse]:
    if not settings.enable_dev_outbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    stmt = select(SimulatedEmail)
    if share_id:
        stmt = stmt.where(SimulatedEmail.share_id == share_id)
    if recipient_email:
        stmt = stmt.where(SimulatedEmail.recipient_email == recipient_email.strip().lower())

    stmt = stmt.order_by(col(SimulatedEmail.id).desc()).limit(limit)
    rows = session.exec(stmt).all()
    return [SimulatedEmailResponse.model_validate(row, from_attributes=True) for row in rows]
