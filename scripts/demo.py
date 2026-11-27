from __future__ import annotations

import argparse
import asyncio
import re
import secrets
import tempfile
from pathlib import Path

import httpx

from secureshare.config import Settings
from secureshare.main import create_app
from secureshare.upstream_client import UpstreamDocumentClient
from secureshare.upstream_mock.app import create_upstream_app


def _extract_otp(body: str) -> str:
    match = re.search(r"\b(\d{6})\b", body)
    if not match:
        raise RuntimeError(f"OTP code not found in simulated email: {body}")
    return match.group(1)


async def run_walkthrough(
    client: httpx.AsyncClient,
    ana_auth: tuple[str, str],
    carlos_auth: tuple[str, str],
) -> None:
    print("1. [UC-01] Operador consulta catalogo del sistema documental existente...")
    docs_resp = await client.get("/api/v1/documents", auth=ana_auth)
    docs_resp.raise_for_status()
    for doc in docs_resp.json():
        print(
            f"   - {doc['id']}: {doc['title']} ({doc['filename']}, sha256={doc['sha256'][:12]}...)"
        )

    print("\n2. [UC-02] Ana comparte DOC-001 con externo autorizado por EMAIL (48h)...")
    share_email = (
        await client.post(
            "/api/v1/shares",
            auth=ana_auth,
            json={
                "document_id": "DOC-001",
                "recipient_email": "gerencia@proveedor-externo.cl",
                "channel": "EMAIL",
            },
        )
    ).json()
    token_1 = share_email["share_url"].rsplit("/s/", 1)[1]
    print(f"   - Share creado: {share_email['id']} | vence: {share_email['expires_at']}")
    print(f"   - URL segura:   {share_email['share_url']}")

    print(
        "\n3. [UC-05 / UC-12] Destinatario inspecciona enlace, solicita OTP y revisa Mock Email..."
    )
    info = (await client.get(f"/api/v1/public/shares/{token_1}")).json()
    print(f"   - Destinatario enmascarado: {info['masked_recipient']}")
    await client.post(f"/api/v1/public/shares/{token_1}/request-otp")
    outbox = (await client.get("/api/v1/dev/outbox", params={"share_id": share_email["id"]})).json()
    otp_msg = next(m for m in outbox if m["kind"] == "OTP_CODE")
    otp_code = _extract_otp(otp_msg["body"])
    print(f"   - Codigo OTP en Mock Email: {otp_code}")

    print("\n4. [UC-06 / UC-07] Destinatario valida OTP de uso unico y descarga el documento...")
    verify = (
        await client.post(
            f"/api/v1/public/shares/{token_1}/verify-otp",
            json={"otp_code": otp_code},
        )
    ).json()
    download = await client.get(
        f"/api/v1/public/shares/{token_1}/download",
        headers={"Authorization": f"Bearer {verify['download_grant']}"},
    )
    print(f"   - Descarga exitosa: HTTP {download.status_code} ({len(download.content)} bytes)")

    print("\n5. [UC-02 / UC-03] Carlos comparte DOC-002 por SECURE_LINK y luego lo revoca...")
    share_link = (
        await client.post(
            "/api/v1/shares",
            auth=carlos_auth,
            json={
                "document_id": "DOC-002",
                "recipient_email": "ana.morales@thinknex.test",
                "channel": "SECURE_LINK",
            },
        )
    ).json()
    token_2 = share_link["share_url"].rsplit("/s/", 1)[1]
    await client.post(f"/api/v1/shares/{share_link['id']}/revoke", auth=carlos_auth)
    revoked_attempt = await client.get(f"/api/v1/public/shares/{token_2}")
    print(f"   - Acceso tras revocacion rechazado con HTTP {revoked_attempt.status_code}")

    print(
        "\n6. [UC-08 / UC-09] Pruebas de rechazo auditado "
        "(token invalido y documento inexistente)..."
    )
    bad_token = await client.get("/api/v1/public/shares/token-inexistente-demo")
    bad_doc = await client.post(
        "/api/v1/shares",
        auth=ana_auth,
        json={
            "document_id": "DOC-NO-EXISTE",
            "recipient_email": "x@cliente.cl",
            "channel": "EMAIL",
        },
    )
    print(
        f"   - Token invalido -> HTTP {bad_token.status_code} | "
        f"Documento inexistente -> HTTP {bad_doc.status_code}"
    )

    print("\n7. [UC-04] Historial de auditoria registrado (quien, cuando, medio y accion):")
    audit_events = (await client.get("/api/v1/audit", auth=ana_auth)).json()
    header = f"{'ID':<4} {'CUANDO (UTC)':<26} {'QUIEN':<30} {'MEDIO':<12} {'ACCION':<18} {'DOC':<8}"
    print("   " + header)
    print("   " + "-" * len(header))
    for ev in reversed(audit_events):
        ts = ev["occurred_at"][:19] + "Z"
        ch = ev["channel"] or "-"
        doc_id = ev["document_id"] or "-"
        row_prefix = f"   {ev['id']:<4} {ts:<26} {ev['actor_id']:<30}"
        print(f"{row_prefix} {ch:<12} {ev['action']:<18} {doc_id:<8}")


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Recorrido automatizado de SecureShare (UC-01..UC-09)"
    )
    parser.add_argument(
        "--base-url",
        default="",
        help=(
            "URL de una instancia en ejecucion (ej. http://localhost:8000). "
            "Si se omite, ejecuta en memoria."
        ),
    )
    parser.add_argument("--ana-user", default="ana.morales@thinknex.test")
    parser.add_argument("--ana-pass", default="demo-ana-2026")
    parser.add_argument("--carlos-user", default="carlos.silva@thinknex.test")
    parser.add_argument("--carlos-pass", default="demo-carlos-2026")
    args = parser.parse_args()

    ana_auth = (args.ana_user, args.ana_pass)
    carlos_auth = (args.carlos_user, args.carlos_pass)

    if args.base_url:
        async with httpx.AsyncClient(base_url=args.base_url, timeout=10.0) as http_client:
            await run_walkthrough(http_client, ana_auth, carlos_auth)
        return

    with tempfile.TemporaryDirectory() as tmp:
        db_path = (Path(tmp) / "demo.db").as_posix()
        seed_dir = Path(__file__).resolve().parents[1] / "seed_docs"
        up_key = f"demo-up-{secrets.token_hex(8)}"
        settings = Settings(
            database_url=f"sqlite:///{db_path}",
            public_base_url="http://localhost:8000",
            upstream_api_base_url="http://mock-upstream",
            upstream_api_key=up_key,
            token_pepper=f"demo-pepper-{secrets.token_hex(16)}",
            internal_users=f"{ana_auth[0]}:{ana_auth[1]},{carlos_auth[0]}:{carlos_auth[1]}",
            enable_dev_outbox=True,
        )
        upstream_app = create_upstream_app(api_key=up_key, seed_dir=seed_dir)
        upstream_client = UpstreamDocumentClient(
            base_url="http://mock-upstream",
            api_key=up_key,
            transport=httpx.ASGITransport(app=upstream_app),
        )
        api_app = create_app(settings=settings, upstream_client=upstream_client)
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api_app),
                base_url="http://localhost:8000",
            ) as http_client:
                await run_walkthrough(http_client, ana_auth, carlos_auth)
        finally:
            api_app.state.engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
