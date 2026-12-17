"""Cliente de Storage contra un transporte simulado (sin red)."""

import json
from collections.abc import Callable

import httpx2 as httpx
import pytest

from app.storage.client import StorageClient, StorageUnavailableError

Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler) -> StorageClient:
    return StorageClient(
        base_url="http://storage.internal/storage/v1",
        public_url="http://localhost:55321/storage/v1",
        secret_key="sb_secret_test",
        bucket="documents",
        transport=httpx.MockTransport(handler),
    )


async def test_upload_never_overwrites_and_sends_secret_only_as_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"Key": "documents/org/doc.pdf"})

    client = make_client(handler)
    await client.upload("org/doc.pdf", b"%PDF-", "application/pdf")
    [request] = seen
    assert request.method == "POST"
    assert request.url.path == "/storage/v1/object/documents/org/doc.pdf"
    assert request.headers["x-upsert"] == "false"
    assert request.headers["apikey"] == "sb_secret_test"
    assert request.headers["content-type"] == "application/pdf"
    assert request.content == b"%PDF-"
    await client.aclose()


async def test_signed_url_uses_public_base_and_download_name() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content) == {"expiresIn": 60}
        return httpx.Response(
            200, json={"signedURL": "/object/sign/documents/org/doc.pdf?token=abc"}
        )

    client = make_client(handler)
    signed = await client.sign("org/doc.pdf", expires_in=60, download_as="Factura enero.pdf")
    assert signed.url == (
        "http://localhost:55321/storage/v1/object/sign/documents/org/doc.pdf"
        "?token=abc&download=Factura%20enero.pdf"
    )
    await client.aclose()


async def test_remove_folder_lists_all_pages_and_skips_subfolders() -> None:
    removed: list[str] = []
    page_size = 1000

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "/object/list/" in request.url.path:
            if body["offset"] == 0:
                items: list[dict[str, str | None]] = [
                    {"name": f"f{i}.pdf", "id": str(i)} for i in range(page_size - 1)
                ]
                items.append({"name": "subcarpeta", "id": None})
                return httpx.Response(200, json=items)
            return httpx.Response(200, json=[{"name": "ultimo.png", "id": "x"}])
        removed.extend(body["prefixes"])
        return httpx.Response(200, json=[])

    client = make_client(handler)
    count = await client.remove_folder("org-1")
    assert count == page_size  # 999 de la primera página + 1 de la segunda
    assert removed[0] == "org-1/f0.pdf"
    assert removed[-1] == "org-1/ultimo.png"
    assert "org-1/subcarpeta" not in removed
    await client.aclose()


@pytest.mark.parametrize("status", [400, 404, 500])
async def test_http_errors_become_storage_unavailable(status: int) -> None:
    client = make_client(lambda _: httpx.Response(status, json={"error": "x"}))
    with pytest.raises(StorageUnavailableError):
        await client.check_bucket()
    await client.aclose()


async def test_network_error_becomes_storage_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin conexión", request=request)

    client = make_client(handler)
    with pytest.raises(StorageUnavailableError) as exc:
        await client.upload("org/doc.pdf", b"x", "application/pdf")
    assert exc.value.status_code == 503
    await client.aclose()
