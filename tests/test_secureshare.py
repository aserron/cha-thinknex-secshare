from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlmodel import Session, select

from secureshare.config import Settings
from secureshare.main import create_app
from secureshare.models import Share, utc_now
from secureshare.security import (
    issue_download_grant,
    verify_basic_credentials,
    verify_download_grant,
)
from secureshare.upstream_client import UpstreamDocumentClient


def _extract_token(share_url: str) -> str:
    return share_url.rstrip("/").rsplit("/s/", 1)[1]


def _extract_otp(body: str) -> str:
    match = re.search(r"\b(\d{6})\b", body)
    assert match is not None, f"No 6-digit OTP found in email body: {body}"
    return match.group(1)


def test_uc01_list_and_get_upstream_documents_and_require_auth(
    client: TestClient,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    unauth = client.get("/api/v1/documents")
    assert unauth.status_code == 401

    bad_auth = client.get("/api/v1/documents", auth=("ana.morales@thinknex.test", "wrong"))
    assert bad_auth.status_code == 401

    ana_auth = operator_accounts["ana"]
    catalog_resp = client.get("/api/v1/documents", auth=ana_auth)
    assert catalog_resp.status_code == 200
    docs = catalog_resp.json()
    assert [d["id"] for d in docs] == [
        "DOC-001",
        "DOC-002",
        "DOC-003",
        "DOC-004",
        "DOC-005",
        "DOC-006",
        "DOC-007",
    ]

    single_resp = client.get("/api/v1/documents/DOC-004", auth=ana_auth)
    assert single_resp.status_code == 200
    doc = single_resp.json()
    assert doc["id"] == "DOC-004"
    assert doc["filename"] == "don-quijote-cap1-cervantes-1605.txt"
    assert len(doc["sha256"]) == 64


def test_uc02_share_via_email_and_secure_link_for_external_and_internal_recipients(
    client: TestClient,
    app,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]
    carlos_auth = operator_accounts["carlos"]

    email_resp = client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={
            "document_id": "DOC-001",
            "recipient_email": "proveedor@externo.cl",
            "channel": "EMAIL",
        },
    )
    assert email_resp.status_code == 201
    email_share = email_resp.json()
    raw_token = _extract_token(email_share["share_url"])

    created_at = datetime.fromisoformat(email_share["created_at"])
    expires_at = datetime.fromisoformat(email_share["expires_at"])
    ttl_seconds = (expires_at - created_at).total_seconds()
    assert abs(ttl_seconds - 48 * 3600) < 5

    with Session(app.state.engine) as session:
        stored_share = session.get(Share, email_share["id"])
        assert stored_share is not None
        assert stored_share.token_hash != raw_token
        assert raw_token not in stored_share.token_hash

    outbox = client.get("/api/v1/dev/outbox", params={"share_id": email_share["id"]}).json()
    assert len(outbox) == 1
    assert outbox[0]["kind"] == "SHARE_INVITATION"
    assert email_share["share_url"] in outbox[0]["body"]

    link_resp = client.post(
        "/api/v1/shares",
        auth=carlos_auth,
        json={
            "document_id": "DOC-002",
            "recipient_email": "ana.morales@thinknex.test",
            "channel": "SECURE_LINK",
        },
    )
    assert link_resp.status_code == 201
    link_share = link_resp.json()

    link_outbox = client.get("/api/v1/dev/outbox", params={"share_id": link_share["id"]}).json()
    assert link_outbox == []

    audit_rows = client.get("/api/v1/audit", auth=ana_auth).json()
    shared_events = [e for e in audit_rows if e["action"] == "DOCUMENT_SHARED"]
    assert len(shared_events) == 2
    assert {e["actor_id"] for e in shared_events} == {ana_auth[0], carlos_auth[0]}
    assert {e["channel"] for e in shared_events} == {"EMAIL", "SECURE_LINK"}


def test_uc05_uc06_uc07_single_use_otp_and_authorized_download(
    client: TestClient,
    seed_dir: Path,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]
    create_resp = client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={
            "document_id": "DOC-001",
            "recipient_email": "contacto@cliente.cl",
            "channel": "EMAIL",
        },
    )
    share = create_resp.json()
    token = _extract_token(share["share_url"])

    info_resp = client.get(f"/api/v1/public/shares/{token}")
    assert info_resp.status_code == 200
    assert info_resp.json()["masked_recipient"] == "c***@cliente.cl"

    otp_req = client.post(f"/api/v1/public/shares/{token}/request-otp")
    assert otp_req.status_code == 200

    emails = client.get("/api/v1/dev/outbox", params={"share_id": share["id"]}).json()
    otp_emails = [m for m in emails if m["kind"] == "OTP_CODE"]
    assert len(otp_emails) == 1
    otp_code = _extract_otp(otp_emails[0]["body"])

    verify_resp = client.post(
        f"/api/v1/public/shares/{token}/verify-otp",
        json={"otp_code": otp_code},
    )
    assert verify_resp.status_code == 200
    grant = verify_resp.json()["download_grant"]

    replay_resp = client.post(
        f"/api/v1/public/shares/{token}/verify-otp",
        json={"otp_code": otp_code},
    )
    assert replay_resp.status_code == 401

    download_resp = client.get(
        f"/api/v1/public/shares/{token}/download",
        headers={"Authorization": f"Bearer {grant}"},
    )
    assert download_resp.status_code == 200
    expected_bytes = (seed_dir / "guia-seguridad-intercambio.md").read_bytes()
    assert (
        hashlib.sha256(download_resp.content).hexdigest()
        == hashlib.sha256(expected_bytes).hexdigest()
    )

    audit_events = client.get(
        "/api/v1/audit",
        auth=ana_auth,
        params={"share_id": share["id"]},
    ).json()
    actions = [e["action"] for e in audit_events]
    assert "DOCUMENT_ACCESSED" in actions
    assert "OTP_VERIFIED" in actions
    assert "OTP_SENT" in actions
    assert "OTP_FAILED" in actions


def test_uc03_revocation_blocks_link_and_existing_download_grant(
    client: TestClient,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]
    carlos_auth = operator_accounts["carlos"]

    share = client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={
            "document_id": "DOC-002",
            "recipient_email": "auditor@externo.cl",
            "channel": "SECURE_LINK",
        },
    ).json()
    token = _extract_token(share["share_url"])

    client.post(f"/api/v1/public/shares/{token}/request-otp")
    emails = client.get("/api/v1/dev/outbox", params={"share_id": share["id"]}).json()
    otp_code = _extract_otp(emails[0]["body"])
    grant = client.post(
        f"/api/v1/public/shares/{token}/verify-otp",
        json={"otp_code": otp_code},
    ).json()["download_grant"]

    revoke_resp = client.post(f"/api/v1/shares/{share['id']}/revoke", auth=carlos_auth)
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "REVOKED"
    assert revoke_resp.json()["revoked_by"] == carlos_auth[0]

    denied_inspect = client.get(f"/api/v1/public/shares/{token}")
    assert denied_inspect.status_code == 410

    denied_download = client.get(
        f"/api/v1/public/shares/{token}/download",
        headers={"Authorization": f"Bearer {grant}"},
    )
    assert denied_download.status_code == 410

    audit_rows = client.get(
        "/api/v1/audit",
        auth=ana_auth,
        params={"share_id": share["id"]},
    ).json()
    assert any(
        e["action"] == "SHARE_REVOKED" and e["actor_id"] == carlos_auth[0] for e in audit_rows
    )
    assert sum(1 for e in audit_rows if e["action"] == "ACCESS_DENIED") == 2


def test_uc04_audit_filtering(
    client: TestClient,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]
    carlos_auth = operator_accounts["carlos"]

    client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={"document_id": "DOC-001", "recipient_email": "ext1@cliente.cl", "channel": "EMAIL"},
    )
    client.post(
        "/api/v1/shares",
        auth=carlos_auth,
        json={
            "document_id": "DOC-003",
            "recipient_email": "ext2@cliente.cl",
            "channel": "SECURE_LINK",
        },
    )

    by_channel = client.get(
        "/api/v1/audit", auth=ana_auth, params={"channel": "SECURE_LINK"}
    ).json()
    assert len(by_channel) == 1
    assert by_channel[0]["document_id"] == "DOC-003"
    assert by_channel[0]["actor_id"] == carlos_auth[0]

    by_actor = client.get("/api/v1/audit", auth=ana_auth, params={"actor_id": ana_auth[0]}).json()
    assert len(by_actor) == 1
    assert by_actor[0]["document_id"] == "DOC-001"


def test_uc08_audit_invalid_token_expired_share_bad_grant_and_otp_lockout(
    client: TestClient,
    app,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]

    unknown = client.get("/api/v1/public/shares/non-existent-random-token")
    assert unknown.status_code == 404

    share = client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={
            "document_id": "DOC-003",
            "recipient_email": "sec@cliente.cl",
            "channel": "SECURE_LINK",
        },
    ).json()
    token = _extract_token(share["share_url"])

    no_grant = client.get(f"/api/v1/public/shares/{token}/download")
    assert no_grant.status_code == 401

    non_ascii_grant = client.get(
        f"/api/v1/public/shares/{token}/download",
        headers={b"Authorization": b"Bearer x.\xe9t\xe9"},
    )
    assert non_ascii_grant.status_code == 401

    client.post(f"/api/v1/public/shares/{token}/request-otp")
    for attempt in range(1, 6):
        wrong = client.post(
            f"/api/v1/public/shares/{token}/verify-otp",
            json={"otp_code": "000000"},
        )
        expected_code = 429 if attempt == 5 else 401
        assert wrong.status_code == expected_code

    with Session(app.state.engine) as session:
        row = session.exec(select(Share).where(Share.id == share["id"])).one()
        row.expires_at = utc_now() - timedelta(minutes=1)
        session.add(row)
        session.commit()

    expired = client.get(f"/api/v1/public/shares/{token}")
    assert expired.status_code == 410

    events = client.get("/api/v1/audit", auth=ana_auth).json()
    reasons = [e["detail"].get("reason") for e in events]
    assert "INVALID_TOKEN" in reasons
    assert "INVALID_OR_EXPIRED_GRANT" in reasons
    assert "OTP_MAX_ATTEMPTS_EXCEEDED" in reasons
    assert "SHARE_EXPIRED" in reasons


def test_uc09_missing_document_and_upstream_outage_are_sanitized_and_audited(
    client: TestClient,
    test_settings: Settings,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]

    missing = client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={"document_id": "DOC-999", "recipient_email": "ext@cliente.cl", "channel": "EMAIL"},
    )
    assert missing.status_code == 404
    assert "upstream-mock" not in missing.text
    assert test_settings.upstream_api_key not in missing.text

    def _failing_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("internal network failure")

    broken_upstream = UpstreamDocumentClient(
        base_url="http://internal-secret-host:8001",
        api_key=test_settings.upstream_api_key,
        transport=httpx.MockTransport(_failing_handler),
    )
    broken_app = create_app(settings=test_settings, upstream_client=broken_upstream)
    with TestClient(broken_app) as broken_client:
        outage = broken_client.post(
            "/api/v1/shares",
            auth=ana_auth,
            json={
                "document_id": "DOC-001",
                "recipient_email": "ext@cliente.cl",
                "channel": "EMAIL",
            },
        )
        assert outage.status_code == 502
        assert "internal-secret-host" not in outage.text

        audit_rows = broken_client.get(
            "/api/v1/audit",
            auth=ana_auth,
            params={"action": "UPSTREAM_ERROR"},
        ).json()
        reasons = {r["detail"].get("reason") for r in audit_rows}
        assert {"DOCUMENT_NOT_FOUND", "UPSTREAM_UNAVAILABLE"}.issubset(reasons)


def test_uc10_to_uc14_ui_routes_and_dev_outbox_flag(
    client: TestClient,
    test_settings: Settings,
    upstream_client: UpstreamDocumentClient,
) -> None:
    op_page = client.get("/")
    assert op_page.status_code == 200
    assert 'lang="es"' in op_page.text
    assert 'id="operator-section"' in op_page.text
    assert 'id="outbox-section"' in op_page.text

    rec_page = client.get("/s/sample-token")
    assert rec_page.status_code == 200
    assert 'id="recipient-section"' in rec_page.text

    prod_settings = test_settings.model_copy(update={"enable_dev_outbox": False})
    prod_app = create_app(settings=prod_settings, upstream_client=upstream_client)
    with TestClient(prod_app) as prod_client:
        hidden = prod_client.get("/api/v1/dev/outbox")
        assert hidden.status_code == 404


def test_audit_events_sqlite_immutability_triggers(
    client: TestClient,
    app,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    ana_auth = operator_accounts["ana"]
    client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={"document_id": "DOC-001", "recipient_email": "ext@cliente.cl", "channel": "EMAIL"},
    )

    with Session(app.state.engine) as session:
        with pytest.raises((OperationalError, IntegrityError)):
            session.exec(text("UPDATE audit_events SET actor_id = 'tampered@evil.test'"))
            session.commit()
        session.rollback()

        with pytest.raises((OperationalError, IntegrityError)):
            session.exec(text("DELETE FROM audit_events"))
            session.commit()
        session.rollback()


def test_async_handlers_do_not_inject_sync_session_and_handle_concurrent_requests(
    app,
    operator_accounts: dict[str, tuple[str, str]],
) -> None:
    import asyncio
    import inspect

    from fastapi.routing import APIRoute

    for route in app.routes:
        if isinstance(route, APIRoute) and inspect.iscoroutinefunction(route.endpoint):
            param_names = set(inspect.signature(route.endpoint).parameters.keys())
            assert "session" not in param_names, (
                f"Async endpoint {route.path} must not inject a sync Session on the event loop"
            )

    async def _exercise_concurrent_shares() -> None:
        ana_auth = operator_accounts["ana"]
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as async_client:
            responses = await asyncio.gather(
                *[
                    async_client.post(
                        "/api/v1/shares",
                        auth=ana_auth,
                        json={
                            "document_id": "DOC-004",
                            "recipient_email": f"user{i}@cliente.cl",
                            "channel": "SECURE_LINK",
                        },
                    )
                    for i in range(6)
                ]
            )
            assert all(r.status_code == 201 for r in responses)

    asyncio.run(_exercise_concurrent_shares())


def test_non_ascii_credentials_are_rejected_without_server_error() -> None:
    from fastapi.security import HTTPBasicCredentials

    pepper = "test-pepper-0123456789"
    grant, _ = issue_download_grant(pepper, "share-1", "a@b.cl", ttl_minutes=5)
    assert verify_download_grant(pepper, grant, "share-1") == "a@b.cl"

    encoded, _sig = grant.split(".", 1)
    assert verify_download_grant(pepper, f"{encoded}.\u00e9\u00e9", "share-1") is None
    assert verify_download_grant(pepper, "x.\u00e9t\u00e9", "share-1") is None

    accounts = {"ana@thinknex.test": "contrase\u00f1a"}
    ok = HTTPBasicCredentials(username="ana@thinknex.test", password="contrase\u00f1a")
    bad = HTTPBasicCredentials(username="ana@thinknex.test", password="wrong")
    assert verify_basic_credentials(ok, accounts) == "ana@thinknex.test"
    assert verify_basic_credentials(bad, accounts) is None
