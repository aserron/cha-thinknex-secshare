from __future__ import annotations

from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError


class UpstreamError(Exception):
    """Base error for upstream document integration failures."""


class UpstreamDocumentNotFoundError(UpstreamError):
    """Raised when the requested document_id does not exist in the upstream system."""


class UpstreamUnavailableError(UpstreamError):
    """Raised when the upstream system cannot be reached or returns an invalid response."""


class UpstreamDocumentMetadata(BaseModel):
    id: str
    title: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str


class UpstreamDocumentClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            headers={"X-Upstream-Api-Key": self._api_key},
            timeout=self._timeout,
            transport=self._transport,
        )

    async def list_documents(self) -> list[UpstreamDocumentMetadata]:
        try:
            async with self._client() as client:
                resp = await client.get("/documents")
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError("Upstream document service unavailable") from exc

        if resp.status_code != 200:
            raise UpstreamUnavailableError("Upstream document service returned an error")

        try:
            return [UpstreamDocumentMetadata.model_validate(item) for item in resp.json()]
        except (ValueError, ValidationError) as exc:
            raise UpstreamUnavailableError("Invalid metadata payload from upstream") from exc

    async def get_document_metadata(self, document_id: str) -> UpstreamDocumentMetadata:
        encoded_id = quote(document_id, safe="")
        try:
            async with self._client() as client:
                resp = await client.get(f"/documents/{encoded_id}")
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError("Upstream document service unavailable") from exc

        if resp.status_code == 404:
            raise UpstreamDocumentNotFoundError("Requested document was not found")
        if resp.status_code != 200:
            raise UpstreamUnavailableError("Upstream document service returned an error")

        try:
            return UpstreamDocumentMetadata.model_validate(resp.json())
        except (ValueError, ValidationError) as exc:
            raise UpstreamUnavailableError("Invalid metadata payload from upstream") from exc

    async def fetch_document_bytes(self, document_id: str) -> tuple[bytes, str]:
        encoded_id = quote(document_id, safe="")
        try:
            async with self._client() as client:
                resp = await client.get(f"/documents/{encoded_id}/content")
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError("Upstream document service unavailable") from exc

        if resp.status_code == 404:
            raise UpstreamDocumentNotFoundError("Requested document was not found")
        if resp.status_code != 200:
            raise UpstreamUnavailableError("Upstream document service returned an error")

        content_type = resp.headers.get("content-type", "application/octet-stream")
        return resp.content, content_type
