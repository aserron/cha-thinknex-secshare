from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from secureshare.config import Settings
from secureshare.db import build_engine, init_db
from secureshare.routers import dev_outbox, internal, public
from secureshare.upstream_client import UpstreamDocumentClient

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    settings: Settings | None = None,
    upstream_client: UpstreamDocumentClient | None = None,
) -> FastAPI:
    cfg = settings or Settings()
    _ = cfg.parsed_internal_users

    engine = build_engine(cfg.database_url)
    init_db(engine)

    client = upstream_client or UpstreamDocumentClient(
        base_url=cfg.upstream_api_base_url,
        api_key=cfg.upstream_api_key,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await run_in_threadpool(init_db, engine)
        try:
            yield
        finally:
            await run_in_threadpool(engine.dispose)

    application = FastAPI(
        title="ThinkNex SecureShare API",
        description="Proportional secure document sharing service with append-only audit trail.",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.state.engine = engine
    application.state.upstream_client = client

    @application.get("/api/v1/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(internal.router)
    application.include_router(public.router)
    application.include_router(dev_outbox.router)

    index_file = STATIC_DIR / "index.html"

    @application.get("/", include_in_schema=False)
    def operator_ui():
        if index_file.is_file():
            return FileResponse(index_file, media_type="text/html; charset=utf-8")
        return JSONResponse({"service": "secureshare-api", "docs": "/docs"})

    @application.get("/s/{token}", include_in_schema=False)
    def recipient_ui(token: str):
        if index_file.is_file():
            return FileResponse(index_file, media_type="text/html; charset=utf-8")
        return JSONResponse({"share_token": token, "api": f"/api/v1/public/shares/{token}"})

    return application


_default_app: FastAPI | None = None
_default_app_lock = asyncio.Lock()


async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    global _default_app
    if _default_app is None:
        async with _default_app_lock:
            if _default_app is None:
                _default_app = await run_in_threadpool(create_app)
    await _default_app(scope, receive, send)
