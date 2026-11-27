from __future__ import annotations

from datetime import datetime

from sqlmodel import Session

from secureshare.models import SimulatedEmail, ensure_utc, utc_now


def queue_share_invitation_email(
    session: Session,
    *,
    share_id: str,
    recipient_email: str,
    sender_email: str,
    document_title: str,
    share_url: str,
    expires_at: datetime,
) -> SimulatedEmail:
    exp_str = ensure_utc(expires_at).strftime("%Y-%m-%d %H:%M UTC")
    email = SimulatedEmail(
        share_id=share_id,
        recipient_email=recipient_email,
        kind="SHARE_INVITATION",
        subject=f"Documento compartido: {document_title}",
        body=(
            f"Estimado/a ({recipient_email}),\n\n"
            f"{sender_email} ha compartido con usted el documento '{document_title}'.\n"
            f"Acceda al enlace seguro antes de {exp_str}:\n{share_url}\n\n"
            "Al abrir el enlace se enviara un codigo OTP de verificacion a este correo."
        ),
        sent_at=utc_now(),
    )
    session.add(email)
    return email


def queue_otp_email(
    session: Session,
    *,
    share_id: str,
    recipient_email: str,
    document_title: str,
    otp_code: str,
    otp_expires_at: datetime,
) -> SimulatedEmail:
    exp_str = ensure_utc(otp_expires_at).strftime("%Y-%m-%d %H:%M UTC")
    email = SimulatedEmail(
        share_id=share_id,
        recipient_email=recipient_email,
        kind="OTP_CODE",
        subject=f"Codigo de verificacion OTP: {otp_code}",
        body=(
            f"Codigo de verificacion para acceder a '{document_title}': {otp_code}\n"
            f"Este codigo es de un solo uso y vence el {exp_str}."
        ),
        sent_at=utc_now(),
    )
    session.add(email)
    return email
