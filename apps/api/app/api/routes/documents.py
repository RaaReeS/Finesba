"""Endpoints de documentos (facturas subidas)."""

import uuid
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response, status

from app.api.deps import CurrentUser, SettingsDep, Storage, UserSession, rate_limit
from app.core.errors import AppError
from app.domain.files import FileTooLargeError
from app.schemas.documents import DocumentOut, DocumentPage, DocumentUploaded, SignedUrlOut
from app.services import documents

router = APIRouter(prefix="/v1/documents", tags=["documentos"])


class LengthRequiredError(AppError):
    status_code = status.HTTP_411_LENGTH_REQUIRED
    code = "length_required"
    message = "La petición debe indicar el tamaño del archivo (Content-Length)."


async def _read_body(request: Request, max_bytes: int) -> bytes:
    """Lee el cuerpo sin aceptar más de `max_bytes`, aunque Content-Length mienta."""
    declared = request.headers.get("content-length")
    if declared is None:
        raise LengthRequiredError()
    try:
        declared_size = int(declared)
    except ValueError:
        raise LengthRequiredError() from None
    too_large = FileTooLargeError(
        f"El archivo supera el tamaño máximo de {max_bytes // (1024 * 1024)} MB."
    )
    if declared_size > max_bytes:
        raise too_large
    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > max_bytes:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentUploaded,
    summary="Subir un documento",
    dependencies=[Depends(rate_limit("upload"))],
    description=(
        "El cuerpo de la petición es el archivo en binario (PDF, JPEG o PNG). "
        "El nombre original va en la cabecera `X-Filename`, codificado como URL. "
        "Se valida el contenido real del archivo, no su extensión."
    ),
)
async def upload_document(
    request: Request,
    user: CurrentUser,
    session: UserSession,
    storage: Storage,
    settings: SettingsDep,
    x_filename: Annotated[str, Header(min_length=1, max_length=1024)],
) -> DocumentUploaded:
    data = await _read_body(request, settings.max_upload_bytes)
    return await documents.upload_document(
        session, storage, settings, user, data=data, filename=unquote(x_filename)
    )


@router.get("", response_model=DocumentPage, summary="Historial de documentos subidos")
async def list_documents(
    user: CurrentUser,
    session: UserSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> DocumentPage:
    return await documents.list_documents(session, user, limit=limit, offset=offset)


@router.get(
    "/{document_id}/url",
    response_model=SignedUrlOut,
    summary="URL firmada temporal para ver o descargar el archivo",
)
async def document_url(
    document_id: uuid.UUID,
    user: CurrentUser,
    session: UserSession,
    storage: Storage,
    settings: SettingsDep,
    download: bool = False,
) -> SignedUrlOut:
    return await documents.signed_url(
        session, storage, settings, user, document_id, download=download
    )


@router.delete(
    "/{document_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar un documento"
)
async def delete_document(
    document_id: uuid.UUID, user: CurrentUser, session: UserSession, storage: Storage
) -> None:
    await documents.delete_document(session, storage, user, document_id)


@router.post(
    "/{document_id}/reprocess",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Volver a procesar un documento",
    dependencies=[Depends(rate_limit("upload"))],
)
async def reprocess_document(
    document_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> DocumentOut:
    return await documents.reprocess_document(session, user, document_id)


@router.get(
    "/{document_id}/pages/{page}",
    summary="Imagen de una página (visor de la revisión)",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def document_page(
    document_id: uuid.UUID,
    page: Annotated[int, Path(ge=1, le=500)],
    request: Request,
    user: CurrentUser,
    session: UserSession,
    storage: Storage,
    zoom: Annotated[int, Query(ge=1, le=2)] = 1,
    rotate: Annotated[int, Query(ge=0, le=270, multiple_of=90)] = 0,
) -> Response:
    image = await documents.page_image(
        session,
        storage,
        request.app.state.page_cache,
        user,
        document_id,
        page=page,
        zoom=zoom,
        rotation=rotate,
    )
    # Privada: nunca en cachés compartidas. El navegador puede reutilizarla 10 min.
    return Response(
        content=image,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=600"},
    )
