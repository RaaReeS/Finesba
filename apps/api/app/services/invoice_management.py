"""Gestión de facturas: listado, etiquetas, datos de organización, lote e historial.

Los importes y datos fiscales solo cambian en la revisión (`services.invoices`).
Aquí se cambian etiquetas, notas, pago y categoría, que no alteran la factura.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError
from app.core.security import AuthUser
from app.db.models import AuditLog, Category, Document, Invoice, ValidationAlert
from app.domain.dates import local_today
from app.schemas.invoices import InvoiceDetail
from app.schemas.management import (
    BulkIn,
    BulkOut,
    CategoryRef,
    HistoryEntry,
    InvoiceDetailsIn,
    InvoiceListItem,
    InvoicePage,
    InvoiceSort,
    PaymentFilter,
    SortOrder,
    TagCount,
)
from app.services import audit
from app.services.documents import _active_org
from app.services.invoices import (
    InvoiceModifiedError,
    _check_category,
    _detail,
    _get_invoice,
)

MAX_TAGS = 20


class NotValidatedError(ConflictError):
    code = "invoice_not_validated"
    message = "Confirma la factura antes de registrar su pago."


class FuturePaymentError(AppError):
    status_code = 422
    code = "payment_date_in_future"
    message = "La fecha de pago no puede ser posterior a hoy."


class TooManyTagsError(AppError):
    status_code = 422
    code = "too_many_tags"
    message = f"Una factura admite como máximo {MAX_TAGS} etiquetas."


@dataclass(frozen=True)
class InvoiceFilters:
    q: str | None = None
    statuses: tuple[str, ...] = ()
    payment: PaymentFilter | None = None
    category: uuid.UUID | Literal["none"] | None = None
    supplier_id: uuid.UUID | None = None
    tag: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_total: Decimal | None = None
    max_total: Decimal | None = None
    sort: InvoiceSort = "created"
    order: SortOrder = "desc"
    limit: int = 25
    offset: int = 0


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _effective_payment(today: date) -> ColumnElement[str]:
    return case(
        (Invoice.payment_status == "paid", "paid"),
        (and_(Invoice.due_date.is_not(None), Invoice.due_date < today), "overdue"),
        else_="pending",
    )


def _conditions(
    org_id: uuid.UUID, f: InvoiceFilters, effective: ColumnElement[str]
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Invoice.organization_id == org_id]
    if f.q:
        pattern = f"%{_escape_like(f.q)}%"
        # Misma expresión que el índice trigram `invoices_search_trgm_idx`.
        searchable = (
            func.coalesce(Invoice.invoice_number, "")
            + " "
            + func.coalesce(Invoice.supplier_name, "")
        )
        conditions.append(
            or_(
                searchable.ilike(pattern, escape="\\"),
                Invoice.supplier_tax_id.ilike(pattern, escape="\\"),
            )
        )
    if f.statuses:
        conditions.append(Invoice.status.in_(f.statuses))
    if f.payment:
        conditions.append(effective == f.payment)
    if f.category == "none":
        conditions.append(Invoice.category_id.is_(None))
    elif f.category is not None:
        conditions.append(Invoice.category_id == f.category)
    if f.supplier_id:
        conditions.append(Invoice.supplier_id == f.supplier_id)
    if f.tag:
        conditions.append(Invoice.tags.contains([f.tag]))
    if f.date_from:
        conditions.append(Invoice.issue_date >= f.date_from)
    if f.date_to:
        conditions.append(Invoice.issue_date <= f.date_to)
    if f.min_total is not None:
        conditions.append(Invoice.total >= f.min_total)
    if f.max_total is not None:
        conditions.append(Invoice.total <= f.max_total)
    return conditions


async def list_invoices(session: AsyncSession, user: AuthUser, f: InvoiceFilters) -> InvoicePage:
    org_id = await _active_org(session, user, write=False)
    effective = _effective_payment(local_today())
    conditions = _conditions(org_id, f, effective)

    total = await session.scalar(select(func.count()).select_from(Invoice).where(*conditions))

    open_alerts = (
        select(func.count())
        .where(
            ValidationAlert.invoice_id == Invoice.id,
            ValidationAlert.resolved_at.is_(None),
            ValidationAlert.severity.in_(("error", "warning")),
        )
        .correlate(Invoice)
        .scalar_subquery()
    )
    sort_column: Any = {
        "issue_date": Invoice.issue_date,
        "due_date": Invoice.due_date,
        "total": Invoice.total,
        "supplier": func.lower(Invoice.supplier_name),
        "created": Invoice.created_at,
    }[f.sort]
    direction = sort_column.asc() if f.order == "asc" else sort_column.desc()
    rows = await session.execute(
        select(
            Invoice,
            effective.label("effective"),
            open_alerts.label("open_alerts"),
            Category.id.label("cat_id"),
            Category.name.label("cat_name"),
            Category.color.label("cat_color"),
            Document.original_filename,
        )
        .outerjoin(Category, Category.id == Invoice.category_id)
        .outerjoin(
            Document,
            and_(Document.id == Invoice.document_id, Document.organization_id == org_id),
        )
        .where(*conditions)
        .order_by(direction.nulls_last(), Invoice.id)
        .limit(f.limit)
        .offset(f.offset)
    )
    items = [
        InvoiceListItem(
            id=inv.id,
            status=inv.status,
            payment_status=row.effective,
            paid_at=inv.paid_at,
            invoice_number=inv.invoice_number,
            issue_date=inv.issue_date,
            due_date=inv.due_date,
            supplier_id=inv.supplier_id,
            supplier_name=inv.supplier_name,
            category=(
                CategoryRef(id=row.cat_id, name=row.cat_name, color=row.cat_color)
                if row.cat_id
                else None
            ),
            total=inv.total,
            currency=inv.currency,
            tags=list(inv.tags or []),
            open_alerts=row.open_alerts,
            document_id=inv.document_id if row.original_filename is not None else None,
            document_filename=row.original_filename,
            created_at=inv.created_at,
        )
        for row in rows
        for inv in (row.Invoice,)
    ]
    return InvoicePage(items=items, total=total or 0, limit=f.limit, offset=f.offset)


async def list_tags(session: AsyncSession, user: AuthUser) -> list[TagCount]:
    org_id = await _active_org(session, user, write=False)
    tags = (
        select(func.unnest(Invoice.tags).label("tag"))
        .where(Invoice.organization_id == org_id)
        .subquery()
    )
    count = func.count().label("n")
    rows = await session.execute(
        select(tags.c.tag, count).group_by(tags.c.tag).order_by(count.desc(), tags.c.tag).limit(200)
    )
    return [TagCount(tag=tag, count=n) for tag, n in rows.all()]


# -- datos de organización ------------------------------------------------------------
def _check_paid_at(paid_at: date | None) -> date:
    if paid_at is None:
        raise AppError("Indica la fecha de pago.")
    if paid_at > local_today():
        raise FuturePaymentError()
    return paid_at


async def update_details(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, body: InvoiceDetailsIn
) -> InvoiceDetail:
    org_id = await _active_org(session, user, write=True)
    invoice = await _get_invoice(session, org_id, invoice_id, lock=True)
    if invoice.updated_at != body.expected_updated_at:
        raise InvoiceModifiedError()
    sent = body.model_fields_set - {"expected_updated_at"}
    changes: dict[str, Any] = {"fields": sorted(sent)}

    if "tags" in sent:
        invoice.tags = body.tags or []
    if "notes" in sent:
        invoice.notes = body.notes
    if "category_id" in sent:
        await _check_category(session, org_id, body.category_id)
        invoice.category_id = body.category_id
    if sent & {"payment_status", "paid_at"}:
        if invoice.status != "validated":
            raise NotValidatedError()
        status = body.payment_status or invoice.payment_status
        if status == "paid":
            invoice.paid_at = _check_paid_at(body.paid_at if "paid_at" in sent else invoice.paid_at)
        else:
            invoice.paid_at = None
        invoice.payment_status = status
        changes["payment_status"] = status
        changes["paid_at"] = invoice.paid_at.isoformat() if invoice.paid_at else None

    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="invoice.details_updated",
        entity_type="invoice",
        entity_id=invoice.id,
        changes=changes,
    )
    await session.commit()
    await session.refresh(invoice)
    return await _detail(session, org_id, invoice)


async def bulk_update(session: AsyncSession, user: AuthUser, body: BulkIn) -> BulkOut:
    org_id = await _active_org(session, user, write=True)
    if body.action == "set_category":
        await _check_category(session, org_id, body.category_id)
    paid_at = _check_paid_at(body.paid_at) if body.action == "mark_paid" else None

    invoices = list(
        await session.scalars(
            select(Invoice)
            .where(Invoice.organization_id == org_id, Invoice.id.in_(set(body.ids)))
            .with_for_update()
        )
    )
    # Las que no existen o son de otra organización cuentan como omitidas.
    skipped = len(set(body.ids)) - len(invoices)
    updated = 0
    tag = body.tag or ""  # el esquema exige etiqueta en add_tag / remove_tag
    for invoice in invoices:
        tags = list(invoice.tags or [])
        if body.action == "set_category":
            invoice.category_id = body.category_id
        elif body.action == "add_tag":
            if tag not in tags:
                if len(tags) >= MAX_TAGS:
                    skipped += 1
                    continue
                invoice.tags = [*tags, tag]
        elif body.action == "remove_tag":
            invoice.tags = [t for t in tags if t != tag]
        else:  # mark_paid / mark_pending: solo facturas confirmadas
            if invoice.status != "validated":
                skipped += 1
                continue
            invoice.payment_status = "paid" if body.action == "mark_paid" else "pending"
            invoice.paid_at = paid_at
        updated += 1
        audit.record(
            session,
            actor_id=uuid.UUID(user.id),
            organization_id=org_id,
            action="invoice.bulk_updated",
            entity_type="invoice",
            entity_id=invoice.id,
            changes={"action": body.action, **({"tag": body.tag} if body.tag else {})},
        )
    await session.commit()
    return BulkOut(updated=updated, skipped=skipped)


# -- historial --------------------------------------------------------------------------
_LABELS = {
    "document.uploaded": "Documento subido",
    "document.processed": "Datos leídos del documento",
    "document.reprocess_requested": "Se pidió volver a leer el documento",
    "invoice.draft_saved": "Borrador guardado",
    "invoice.validated": "Factura confirmada",
    "invoice.reopened": "Factura reabierta",
    "invoice.details_updated": "Datos de organización actualizados",
    "invoice.bulk_updated": "Cambio en lote",
}
_FIELD_LABELS = {
    "invoice_number": "número",
    "issue_date": "fecha de emisión",
    "due_date": "vencimiento",
    "supplier_name": "proveedor",
    "supplier_tax_id": "NIF/CIF del proveedor",
    "supplier_iban": "IBAN",
    "customer_name": "cliente",
    "customer_tax_id": "NIF/CIF del cliente",
    "currency": "moneda",
    "subtotal": "base imponible",
    "tax_total": "impuestos",
    "withholding_total": "retención",
    "total": "total",
    "taxes": "desglose de impuestos",
    "tags": "etiquetas",
    "notes": "notas",
    "category_id": "categoría",
    "payment_status": "estado de pago",
    "paid_at": "fecha de pago",
}
_BULK_LABELS = {
    "set_category": "categoría cambiada",
    "add_tag": "etiqueta añadida",
    "remove_tag": "etiqueta quitada",
    "mark_paid": "marcada como pagada",
    "mark_pending": "marcada como pendiente de pago",
}
_SOURCES = {"pdf_text": "texto del PDF", "ocr": "OCR", "mixed": "texto del PDF y OCR"}


def _fields(names: list[str]) -> str:
    return ", ".join(_FIELD_LABELS.get(n, n) for n in names)


def _details(action: str, changes: dict[str, Any]) -> list[str]:
    out: list[str] = []
    if action == "document.processed":
        source = _SOURCES.get(str(changes.get("text_source")), "texto")
        out.append(f"Leído con {source}; {changes.get('fields_found', 0)} datos encontrados.")
    elif action == "invoice.validated":
        if edited := changes.get("edited_fields"):
            out.append(f"Corregido respecto a lo leído: {_fields(edited)}.")
        if warnings := changes.get("acknowledged_warnings"):
            out.append(f"Avisos revisados: {len(warnings)}.")
    elif action == "invoice.details_updated":
        if fields := changes.get("fields"):
            out.append(f"Cambios: {_fields(fields)}.")
        if changes.get("payment_status") == "paid" and changes.get("paid_at"):
            out.append(f"Pagada el {date.fromisoformat(changes['paid_at']):%d/%m/%Y}.")
    elif action == "invoice.bulk_updated":
        label = _BULK_LABELS.get(str(changes.get("action")), "cambio")
        tag = changes.get("tag")
        out.append(f"{label.capitalize()}{f' «{tag}»' if tag else ''}.")
    elif action == "document.uploaded" and changes.get("duplicate"):
        out.append("Era un archivo ya subido antes.")
    return out


async def history(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID
) -> list[HistoryEntry]:
    org_id = await _active_org(session, user, write=False)
    invoice = await _get_invoice(session, org_id, invoice_id)
    targets = [and_(AuditLog.entity_type == "invoice", AuditLog.entity_id == invoice.id)]
    if invoice.document_id is not None:
        targets.append(
            and_(AuditLog.entity_type == "document", AuditLog.entity_id == invoice.document_id)
        )
    rows = await session.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == org_id, or_(*targets))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(50)
    )
    me = uuid.UUID(user.id)
    return [
        HistoryEntry(
            action=row.action,
            label=_LABELS.get(row.action, row.action),
            # Los nombres de otras personas no se muestran: los perfiles son privados.
            actor="system" if row.actor_id is None else "you" if row.actor_id == me else "member",
            created_at=row.created_at,
            details=_details(row.action, row.changes),
        )
        for row in rows
    ]
