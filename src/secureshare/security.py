from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta

from fastapi.security import HTTPBasicCredentials


def generate_capability_token() -> str:
    return secrets.token_urlsafe(32)


def hash_capability_token(pepper: str, raw_token: str) -> str:
    return hmac.new(
        pepper.encode("utf-8"),
        f"share-token:{raw_token}".encode(),
        hashlib.sha256,
    ).hexdigest()


def generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(pepper: str, share_id: str, otp_code: str) -> str:
    return hmac.new(
        pepper.encode("utf-8"),
        f"share-otp:{share_id}:{otp_code}".encode(),
        hashlib.sha256,
    ).hexdigest()


def verify_digest(actual_hex: str, expected_hex: str) -> bool:
    return hmac.compare_digest(actual_hex, expected_hex)


def issue_download_grant(
    pepper: str,
    share_id: str,
    recipient_email: str,
    ttl_minutes: int,
) -> tuple[str, datetime]:
    expires_at = datetime.now(UTC) + timedelta(minutes=ttl_minutes)
    payload = {
        "sid": share_id,
        "sub": recipient_email,
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    signature = hmac.new(
        pepper.encode("utf-8"),
        f"download-grant:{encoded}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{encoded}.{signature}", expires_at


def verify_download_grant(
    pepper: str,
    grant_token: str,
    expected_share_id: str,
) -> str | None:
    if "." not in grant_token:
        return None
    encoded, provided_sig = grant_token.split(".", 1)
    expected_sig = hmac.new(
        pepper.encode("utf-8"),
        f"download-grant:{encoded}".encode(),
        hashlib.sha256,
    ).hexdigest()
    # Compare as bytes: compare_digest raises TypeError on non-ASCII str, and Starlette
    # decodes headers as latin-1, so a crafted Bearer value would otherwise yield a 500.
    if not hmac.compare_digest(provided_sig.encode("utf-8"), expected_sig.encode("utf-8")):
        return None

    padding = "=" * (-len(encoded) % 4)
    try:
        raw = base64.urlsafe_b64decode(encoded + padding)
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None

    if payload.get("sid") != expected_share_id:
        return None
    exp = payload.get("exp")
    if not isinstance(exp, int) or exp <= int(datetime.now(UTC).timestamp()):
        return None
    sub = payload.get("sub")
    return sub if isinstance(sub, str) and sub else None


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    visible = local[0] if local else "*"
    return f"{visible}***@{domain}"


def verify_basic_credentials(
    credentials: HTTPBasicCredentials,
    accounts: dict[str, str],
) -> str | None:
    candidate_user = credentials.username.strip().lower()
    expected_password = accounts.get(candidate_user)
    provided = credentials.password.encode("utf-8")
    if expected_password is None:
        secrets.compare_digest(provided, b"dummy-constant-time-guard")
        return None
    # Bytes comparison also tolerates non-ASCII passwords configured in INTERNAL_USERS.
    if not secrets.compare_digest(provided, expected_password.encode("utf-8")):
        return None
    return candidate_user
