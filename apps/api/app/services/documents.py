"""Casos de uso de los documentos: subir, listar, firmar descargas y eliminar.

Todas las operaciones trabajan en la organización activa del usuario (la
predeterminada de su perfil) y se ejecutan en una sesión con RLS. Además se
filtra explícitamente por organización y se comprueba el rol: la autorización
no depende de una sola capa.

Orden de las operaciones con Storage:
- Subida: primero el archivo y después la fila. Si la base de datos falla, se
  borra el archivo (compensación) para no dejar huérfanos.
- Borrado: primero la fila y después el archivo. Si Storage fallara, queda un
  archivo sin referencia (inaccesible) en lugar de una fila que apunta a nada.
"""

import asyncio
import logging
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.security import AuthUser
from app.db.models import Document, Invoice, ProcessingJob, Profile
from app.demo.guard import check_demo_upload
from app.domain.files import FileLimits, clean_filename, inspect_file
from app.pipeline.render import PageCache, render_page
from app.schemas.documents import (
    DocumentOut,
    DocumentPage,
    DocumentUploaded,
    DuplicateOf,
    InvoiceSummary,
    SignedUrlOut,
)
from app.services import audit
from app.storage.client import StorageClient, StorageUnavailableError

logger = logging.getLogger(__name__)


class NoOrganizationError(ConflictError):
    code = "no_active_organization"
    message = "Tu cuenta no tiene una organización activa."


class AlreadyProcessingError(ConflictError):
    code = "document_already_processing"
    message = "El documento ya está en cola o procesándose."


class NotReprocessableError(ConflictError):
    code = "document_not_reprocessable"
    message = "Este documento no se puede volver a procesar."


class ValidatedInvoiceError(ConflictError):
    code = "document_has_validated_invoice"
    message = "No se puede eliminar: la factura de este documento ya está confirmada."


def limits_from(settings: Settings) -> FileLimits:
    return FileLimits(
        max_bytes=settings.max_upload_bytes,
        max_pdf_pages=settings.max_pdf_pages,
        max_image_pixels=settings.max_image_pixels,
    )


async def _active_org(session: AsyncSession, user: AuthUser, *, write: bool) -> uuid.UUID:
    profile = await session.get(Profile, uuid.UUID(user.id))
    org_id = profile.default_organization_id if profile else None
    if org_id is None:
        raise NoOrganizationError()
    if write:
        can_write = await session.scalar(text("select private.can_write(:org)"), {"org": org_id})
        if not can_write:
            raise ForbiddenError(
                "Tu rol en esta organización no permite subir ni eliminar documentos."
            )
    return org_id


def _to_out(doc: Document, invoice_id: uuid.UUID | None, status: str | None) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        size_bytes=doc.size_bytes,
        page_count=doc.page_count,
        created_at=doc.created_at,
        invoice_id=invoice_id,
        status=status,  # Pydantic lo valida contra el Literal del esquema
    )


async def upload_document(
    session: AsyncSession,
    storage: StorageClient,
    settings: Settings,
    user: AuthUser,
    *,
    data: bytes,
    filename: str,
) -> DocumentUploaded:
    user_id = uuid.UUID(user.id)
    org_id = await _active_org(session, user, write=True)
    await check_demo_upload(session, settings, org_id)
    name = clean_filename(filename)
    # PyMuPDF y Pillow son código síncrono que usa CPU: se ejecutan en otro hilo
    # para no bloquear el bucle de eventos mientras atiende otras peticiones.
    info = await asyncio.to_thread(inspect_file, data, name, limits_from(settings))

    previous = await session.scalar(
        select(Document)
        .where(Document.organization_id == org_id, Document.sha256 == info.sha256)
        .order_by(Document.created_at)
        .limit(1)
    )

    doc_id = uuid.uuid4()
    path = f"{org_id}/{doc_id}{info.extension}"
    await storage.upload(path, data, info.mime_type)

    try:
        doc = Document(
            id=doc_id,
            organization_id=org_id,
            uploaded_by=user_id,
            storage_path=path,
            original_filename=name,
            mime_type=info.mime_type,
            size_bytes=info.size_bytes,
            sha256=info.sha256,
            page_count=info.page_count,
        )
        session.add(doc)
        await session.flush()  # el documento debe existir antes que sus dependientes
        invoice = Invoice(organization_id=org_id, document_id=doc_id, created_by=user_id)
        session.add_all([invoice, ProcessingJob(organization_id=org_id, document_id=doc_id)])
        audit.record(
            session,
            actor_id=user_id,
            organization_id=org_id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc_id,
            changes={
                "mime_type": info.mime_type,
                "size_bytes": info.size_bytes,
                "page_count": info.page_count,
                "duplicate": previous is not None,
            },
        )
        await session.commit()
    except BaseException:
        await session.rollback()
        try:
            await storage.remove([path])
        except StorageUnavailableError:
            logger.error(
                "No se pudo borrar el archivo tras un fallo", extra={"document": str(doc_id)}
            )
        raise

    await session.refresh(doc)
    await session.refresh(invoice)
    out = _to_out(doc, invoice.id, invoice.status)
    duplicate = (
        DuplicateOf(
            id=previous.id,
            original_filename=previous.original_filename,
            created_at=previous.created_at,
        )
        if previous is not None
        else None
    )
    return DocumentUploaded(**out.model_dump(), duplicate_of=duplicate)


_SUMMARY_STATUSES = ("needs_review", "validated")


def _summary(invoice: Invoice | None) -> InvoiceSummary | None:
    if invoice is None or invoice.status not in _SUMMARY_STATUSES:
        return None
    return InvoiceSummary(
        supplier_name=invoice.supplier_name,
        invoice_number=invoice.invoice_number,
        issue_date=invoice.issue_date,
        total=invoice.total,
        currency=invoice.currency,
    )


async def list_documents(
    session: AsyncSession, user: AuthUser, *, limit: int, offset: int
) -> DocumentPage:
    org_id = await _active_org(session, user, write=False)
    total = await session.scalar(
        select(func.count()).select_from(Document).where(Document.organization_id == org_id)
    )
    # Último trabajo de cada documento (para mostrar el motivo de un fallo).
    last_job = (
        select(ProcessingJob.error_message)
        .where(ProcessingJob.document_id == Document.id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
        .correlate(Document)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Document, Invoice, last_job)
        .outerjoin(Invoice, Invoice.document_id == Document.id)
        .where(Document.organization_id == org_id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = []
    for doc, invoice, error in rows.all():
        out = _to_out(doc, invoice.id if invoice else None, invoice.status if invoice else None)
        out.summary = _summary(invoice)
        if out.status == "failed":
            out.error_message = error
        items.append(out)
    return DocumentPage(items=items, total=total or 0, limit=limit, offset=offset)


async def reprocess_document(
    session: AsyncSession, user: AuthUser, document_id: uuid.UUID
) -> DocumentOut:
    """Encola un nuevo procesamiento (p. ej. tras un fallo). Nunca toca facturas confirmadas."""
    user_id = uuid.UUID(user.id)
    org_id = await _active_org(session, user, write=True)
    doc = await _get_document(session, org_id, document_id)
    invoice = await session.scalar(
        select(Invoice)
        .where(Invoice.document_id == doc.id, Invoice.organization_id == org_id)
        .with_for_update()
    )
    if invoice is None or invoice.status == "validated":
        raise NotReprocessableError()
    active = await session.scalar(
        select(func.count())
        .select_from(ProcessingJob)
        .where(ProcessingJob.document_id == doc.id, ProcessingJob.status.in_(("queued", "running")))
    )
    if active:
        raise AlreadyProcessingError()
    invoice.status = "pending_processing"
    session.add(ProcessingJob(organization_id=org_id, document_id=doc.id))
    try:
        await session.flush()
    except IntegrityError as exc:  # índice único: ya hay un trabajo activo
        await session.rollback()
        raise AlreadyProcessingError() from exc
    audit.record(
        session,
        actor_id=user_id,
        organization_id=org_id,
        action="document.reprocess_requested",
        entity_type="document",
        entity_id=doc.id,
    )
    await session.commit()
    return _to_out(doc, invoice.id, "pending_processing")


async def _get_document(
    session: AsyncSession, org_id: uuid.UUID, document_id: uuid.UUID
) -> Document:
    doc = await session.scalar(
        select(Document).where(Document.id == document_id, Document.organization_id == org_id)
    )
    if doc is None:
        # Mismo error si no existe o si es de otra organización: no se revela cuál.
        raise NotFoundError("El documento no existe.")
    return doc


async def signed_url(
    session: AsyncSession,
    storage: StorageClient,
    settings: Settings,
    user: AuthUser,
    document_id: uuid.UUID,
    *,
    download: bool,
) -> SignedUrlOut:
    org_id = await _active_org(session, user, write=False)
    doc = await _get_document(session, org_id, document_id)
    signed = await storage.sign(
        doc.storage_path,
        expires_in=settings.signed_url_seconds,
        download_as=doc.original_filename if download else None,
    )
    return SignedUrlOut(url=signed.url, expires_at=signed.expires_at)


async def delete_document(
    session: AsyncSession, storage: StorageClient, user: AuthUser, document_id: uuid.UUID
) -> None:
    user_id = uuid.UUID(user.id)
    org_id = await _active_org(session, user, write=True)
    doc = await _get_document(session, org_id, document_id)
    invoice = await session.scalar(
        select(Invoice).where(Invoice.document_id == doc.id, Invoice.organization_id == org_id)
    )
    if invoice is not None and invoice.status == "validated":
        raise ValidatedInvoiceError()

    path = doc.storage_path
    if invoice is not None:
        await session.delete(invoice)
    await session.delete(doc)  # en cascada: trabajos y resultados de extracción
    audit.record(
        session,
        actor_id=user_id,
        organization_id=org_id,
        action="document.deleted",
        entity_type="document",
        entity_id=doc.id,
    )
    await session.commit()

    try:
        await storage.remove([path])
    except StorageUnavailableError:
        logger.error("Archivo huérfano tras borrar el documento", extra={"document": str(doc.id)})


class PageNotFoundError(NotFoundError):
    message = "La página no existe."


async def page_image(
    session: AsyncSession,
    storage: StorageClient,
    cache: PageCache,
    user: AuthUser,
    document_id: uuid.UUID,
    *,
    page: int,
    zoom: int,
    rotation: int = 0,
) -> bytes:
    """Imagen JPEG de una página. Se comprueba el acceso antes de mirar la caché."""
    org_id = await _active_org(session, user, write=False)
    doc = await _get_document(session, org_id, document_id)
    if not 1 <= page <= (doc.page_count or 1):
        raise PageNotFoundError()
    # La ruta incluye la organización y un UUID: la clave no se puede compartir entre cuentas.
    key = (doc.storage_path, page, zoom, rotation)
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await storage.download(doc.storage_path)
    try:
        image = await asyncio.to_thread(render_page, data, doc.mime_type, page, zoom, rotation)
    except IndexError as exc:
        raise PageNotFoundError() from exc
    cache.put(key, image)
    return image
