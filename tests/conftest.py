from __future__ import annotations

import secrets
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from secureshare.config import Settings
from secureshare.main import create_app
from secureshare.upstream_client import UpstreamDocumentClient
from secureshare.upstream_mock.app import create_upstream_app


@pytest.fixture()
def operator_accounts() -> dict[str, tuple[str, str]]:
    ana_pw = f"pw-{secrets.token_hex(8)}"
    carlos_pw = f"pw-{secrets.token_hex(8)}"
    return {
        "ana": ("ana.morales@thinknex.test", ana_pw),
        "carlos": ("carlos.silva@thinknex.test", carlos_pw),
    }


@pytest.fixture()
def test_settings(tmp_path: Path, operator_accounts: dict[str, tuple[str, str]]) -> Settings:
    ana_email, ana_pw = operator_accounts["ana"]
    carlos_email, carlos_pw = operator_accounts["carlos"]
    db_file = tmp_path / "test_secureshare.db"
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        public_base_url="http://testserver",
        upstream_api_base_url="http://upstream-mock",
        upstream_api_key=f"upkey-{secrets.token_hex(12)}",
        token_pepper=f"pepper-{secrets.token_hex(16)}",
        internal_users=f"{ana_email}:{ana_pw},{carlos_email}:{carlos_pw}",
        share_ttl_hours=48,
        otp_ttl_minutes=10,
        otp_max_attempts=5,
        download_grant_ttl_minutes=15,
        enable_dev_outbox=True,
    )


@pytest.fixture()
def seed_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "seed_docs"


@pytest.fixture()
def upstream_client(test_settings: Settings, seed_dir: Path) -> UpstreamDocumentClient:
    upstream_app = create_upstream_app(
        api_key=test_settings.upstream_api_key,
        seed_dir=seed_dir,
    )
    transport = httpx.ASGITransport(app=upstream_app)
    return UpstreamDocumentClient(
        base_url="http://upstream-mock",
        api_key=test_settings.upstream_api_key,
        transport=transport,
    )


@pytest.fixture()
def app(test_settings: Settings, upstream_client: UpstreamDocumentClient):
    application = create_app(settings=test_settings, upstream_client=upstream_client)
    try:
        yield application
    finally:
        application.state.engine.dispose()


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
