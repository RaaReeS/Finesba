"""Cliente mínimo de Supabase Storage (API REST).

Solo la API usa este cliente, con la clave secreta del proyecto. El bucket es
privado: los navegadores nunca acceden a él con credenciales propias, solo con
URLs firmadas de corta duración que genera la API tras comprobar permisos.

Las rutas de los objetos las construye la API (`<organization_id>/<uuid>.<ext>`)
y nunca contienen texto del usuario.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import httpx2 as httpx

from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

_LIST_PAGE_SIZE = 1000
_REMOVE_BATCH_SIZE = 1000


class StorageUnavailableError(AppError):
    status_code = 503
    code = "storage_unavailable"
    message = "El almacenamiento de documentos no está disponible. Inténtalo más tarde."


@dataclass(frozen=True)
class SignedUrl:
    url: str
    expires_at: datetime


class StorageClient:
    def __init__(
        self,
        *,
        base_url: str,
        public_url: str,
        secret_key: str,
        bucket: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._bucket = bucket
        self._public_url = public_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"apikey": secret_key},
            timeout=timeout,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _object(self, path: str) -> str:
        return quote(f"{self._bucket}/{path}")

    async def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        try:
            response = await self._client.request(method, url, **kwargs)  # type: ignore[arg-type]
        except httpx.HTTPError as exc:
            logger.error("Storage no responde", extra={"error": type(exc).__name__})
            raise StorageUnavailableError() from exc
        if response.status_code >= 400:
            # El cuerpo de error de Storage no contiene datos del archivo; se registra
            # solo el código para el diagnóstico.
            logger.error(
                "Error de Storage",
                extra={
                    "status": response.status_code,
                    "op": method,
                    "error": _error_code(response),
                },
            )
            raise StorageUnavailableError()
        return response

    async def upload(self, path: str, data: bytes, content_type: str) -> None:
        await self._request(
            "POST",
            f"/object/{self._object(path)}",
            content=data,
            headers={
                "Content-Type": content_type,
                "x-upsert": "false",  # nunca sobrescribe un objeto existente
                "Cache-Control": "private, max-age=0, no-store",
            },
        )

    async def download(self, path: str) -> bytes:
        response = await self._request("GET", f"/object/{self._object(path)}")
        return response.content

    async def sign(
        self, path: str, *, expires_in: int, download_as: str | None = None
    ) -> SignedUrl:
        response = await self._request(
            "POST", f"/object/sign/{self._object(path)}", json={"expiresIn": expires_in}
        )
        signed = response.json()["signedURL"]  # relativa: /object/sign/<bucket>/<ruta>?token=…
        url = f"{self._public_url}{signed}"
        if download_as is not None:
            url += f"&download={quote(download_as)}"
        return SignedUrl(url=url, expires_at=datetime.now(UTC) + timedelta(seconds=expires_in))

    async def remove(self, paths: list[str]) -> None:
        for start in range(0, len(paths), _REMOVE_BATCH_SIZE):
            batch = paths[start : start + _REMOVE_BATCH_SIZE]
            await self._request("DELETE", f"/object/{self._bucket}", json={"prefixes": batch})

    async def list_folder(self, folder: str) -> list[str]:
        """Rutas completas de los objetos dentro de una carpeta (un nivel)."""
        names: list[str] = []
        offset = 0
        while True:
            response = await self._request(
                "POST",
                f"/object/list/{self._bucket}",
                json={"prefix": f"{folder}/", "limit": _LIST_PAGE_SIZE, "offset": offset},
            )
            page = [item["name"] for item in response.json() if item.get("id")]
            names.extend(f"{folder}/{name}" for name in page)
            if len(response.json()) < _LIST_PAGE_SIZE:
                return names
            offset += _LIST_PAGE_SIZE

    async def remove_folder(self, folder: str) -> int:
        paths = await self.list_folder(folder)
        await self.remove(paths)
        return len(paths)

    async def check_bucket(self) -> None:
        """Lanza StorageUnavailableError si el bucket no existe o no responde."""
        await self._request("GET", f"/bucket/{quote(self._bucket)}")


def _error_code(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return "invalid_body"
    return str(body.get("error") or body.get("code") or "unknown")


def storage_from_settings(settings: Settings) -> StorageClient | None:
    """Cliente de Storage, o None si faltan la URL o la clave secreta."""
    key = settings.supabase_secret_key
    if settings.storage_url is None or settings.storage_public_url is None or key is None:
        return None
    return StorageClient(
        base_url=settings.storage_url,
        public_url=settings.storage_public_url,
        secret_key=key.get_secret_value(),
        bucket=settings.storage_bucket,
    )
