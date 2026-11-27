from __future__ import annotations

import hashlib
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel


class UpstreamDocumentItem(BaseModel):
    id: str
    title: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str


def _load_catalog(seed_dir: Path) -> dict[str, dict[str, str]]:
    catalog_path = seed_dir / "catalog.json"
    if not catalog_path.is_file():
        raise RuntimeError(f"Seed catalog not found at {catalog_path}")
    entries = json.loads(catalog_path.read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in entries}


def _build_metadata(seed_dir: Path, entry: dict[str, str]) -> UpstreamDocumentItem:
    file_path = (seed_dir / entry["filename"]).resolve()
    if not file_path.is_file() or seed_dir.resolve() not in file_path.parents:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file missing")
    data = file_path.read_bytes()
    return UpstreamDocumentItem(
        id=entry["id"],
        title=entry["title"],
        filename=entry["filename"],
        content_type=entry["content_type"],
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def create_upstream_app(
    api_key: str | None = None,
    seed_dir: Path | None = None,
) -> FastAPI:
    def resolve_api_key() -> str:
        key = api_key if api_key is not None else os.getenv("UPSTREAM_API_KEY", "").strip()
        if not key:
            raise RuntimeError("UPSTREAM_API_KEY environment variable is required")
        return key

    def resolve_seed_dir() -> Path:
        if seed_dir is not None:
            return seed_dir
        return Path(os.getenv("SEED_DOCS_DIR", "./seed_docs"))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        resolve_api_key()
        _load_catalog(resolve_seed_dir())
        yield

    upstream = FastAPI(
        title="ThinkNex Mock Upstream Document API",
        version="0.1.0",
        lifespan=lifespan,
    )

    def verify_upstream_key(
        x_upstream_api_key: Annotated[str | None, Header()] = None,
    ) -> None:
        expected = resolve_api_key()
        if not x_upstream_api_key or not secrets.compare_digest(
            x_upstream_api_key.encode("utf-8"),
            expected.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid upstream credentials",
            )

    @upstream.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @upstream.get(
        "/documents",
        response_model=list[UpstreamDocumentItem],
        dependencies=[Depends(verify_upstream_key)],
    )
    def list_documents() -> list[UpstreamDocumentItem]:
        base = resolve_seed_dir()
        catalog = _load_catalog(base)
        return [_build_metadata(base, entry) for entry in catalog.values()]

    @upstream.get(
        "/documents/{document_id}",
        response_model=UpstreamDocumentItem,
        dependencies=[Depends(verify_upstream_key)],
    )
    def get_document(document_id: str) -> UpstreamDocumentItem:
        base = resolve_seed_dir()
        catalog = _load_catalog(base)
        entry = catalog.get(document_id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return _build_metadata(base, entry)

    @upstream.get(
        "/documents/{document_id}/content",
        dependencies=[Depends(verify_upstream_key)],
    )
    def get_document_content(document_id: str) -> FileResponse:
        base = resolve_seed_dir()
        catalog = _load_catalog(base)
        entry = catalog.get(document_id)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        meta = _build_metadata(base, entry)
        file_path = (base / meta.filename).resolve()
        return FileResponse(
            path=file_path,
            media_type=meta.content_type,
            filename=meta.filename,
        )

    return upstream


app = create_upstream_app()
