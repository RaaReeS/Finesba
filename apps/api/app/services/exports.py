"""Exportación de facturas: consulta con filtros, auditoría y generación del archivo."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import AuthUser
from app.db.models import Category, Invoice, InvoiceTax, Organization, Supplier
from app.domain.dates import MADRID, local_today
from app.exports.formats import MEDIA_TYPES, ExportFormat, filename, render
from app.exports.model import PAYMENT_LABELS, STATUS_LABELS, ExportInvoice, ExportMeta, ExportTax
from app.services import audit
from app.services.documents import _active_org
from app.services.invoice_management import _effective_payment

# Por encima, el archivo tarda y ocupa demasiado para generarlo en la petición.
MAX_EXPORT_ROWS = 5000


class ExportTooLargeError(AppError):
    status_code = 422
    code = "export_too_large"
    message = (
        f"La exportación supera las {MAX_EXPORT_ROWS} facturas. "
        "Acota las fechas o los filtros y exporta por partes."
    )


class InvalidExportRangeError(AppError):
    status_code = 422
    code = "invalid_period"
    message = "La fecha inicial no puede ser posterior a la final."


@dataclass(frozen=True)
class ExportFilters:
    date_from: date | None = None
    date_to: date | None = None
    supplier_ids: tuple[uuid.UUID, ...] = ()
    # UUID de categoría o «none» (sin categoría); varias a la vez.
    categories: tuple[uuid.UUID | Literal["none"], ...] = ()
    statuses: tuple[str, ...] = ()
    payment: str | None = None
    ids: tuple[uuid.UUID, ...] = ()  # selección de la tabla de facturas


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    media_type: str
    filename: str
    count: int


def _conditions(org_id: uuid.UUID, f: ExportFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Invoice.organization_id == org_id]
    if f.ids:
        conditions.append(Invoice.id.in_(f.ids))
    if f.date_from:
        conditions.append(Invoice.issue_date >= f.date_from)
    if f.date_to:
        conditions.append(Invoice.issue_date <= f.date_to)
    if f.supplier_ids:
        conditions.append(Invoice.supplier_id.in_(f.supplier_ids))
    if f.categories:
        category_ids = [c for c in f.categories if c != "none"]
        options: list[ColumnElement[bool]] = []
        if category_ids:
            options.append(Invoice.category_id.in_(category_ids))
        if "none" in f.categories:
            options.append(Invoice.category_id.is_(None))
        conditions.append(or_(*options))
    if f.statuses:
        conditions.append(Invoice.status.in_(f.statuses))
    if f.payment:
        # El pago solo existe en facturas confirmadas.
        conditions.append(Invoice.status == "validated")
        conditions.append(_effective_payment(local_today()) == f.payment)
    return conditions


async def _describe(
    session: AsyncSession, org_id: uuid.UUID, f: ExportFilters
) -> tuple[tuple[str, str], ...]:
    """Filtros en palabras, para el informe y la hoja «Información»."""

    def es(d: date) -> str:
        return d.strftime("%d/%m/%Y")

    lines: list[tuple[str, str]] = []
    if f.ids:
        lines.append(("Selección", f"{len(f.ids)} factura(s) elegidas en la tabla"))
    if f.date_from and f.date_to:
        lines.append(("Periodo (fecha de emisión)", f"{es(f.date_from)} – {es(f.date_to)}"))
    elif f.date_from:
        lines.append(("Periodo (fecha de emisión)", f"desde el {es(f.date_from)}"))
    elif f.date_to:
        lines.append(("Periodo (fecha de emisión)", f"hasta el {es(f.date_to)}"))
    else:
        lines.append(("Periodo", "Todas las fechas"))
    if f.supplier_ids:
        names = await session.scalars(
            select(Supplier.name)
            .where(Supplier.organization_id == org_id, Supplier.id.in_(f.supplier_ids))
            .order_by(Supplier.name)
        )
        lines.append(("Proveedores", ", ".join(names) or "—"))
    if f.categories:
        category_ids = [c for c in f.categories if c != "none"]
        names_list = (
            list(
                await session.scalars(
                    select(Category.name)
                    .where(  # Las comunes del sistema no tienen organización.
                        or_(Category.organization_id == org_id, Category.organization_id.is_(None)),
                        Category.id.in_(category_ids),
                    )
                    .order_by(Category.name)
                )
            )
            if category_ids
            else []
        )
        if "none" in f.categories:
            names_list.append("Sin categoría")
        lines.append(("Categorías", ", ".join(names_list) or "—"))
    lines.append(
        (
            "Estados",
            ", ".join(STATUS_LABELS[s] for s in f.statuses) if f.statuses else "Todos",
        )
    )
    if f.payment:
        lines.append(("Pago", PAYMENT_LABELS[f.payment]))
    return tuple(lines)


async def export_invoices(
    session: AsyncSession, user: AuthUser, fmt: ExportFormat, f: ExportFilters
) -> ExportFile:
    if f.date_from and f.date_to and f.date_from > f.date_to:
        raise InvalidExportRangeError()
    org_id = await _active_org(session, user, write=False)
    conditions = _conditions(org_id, f)

    effective = _effective_payment(local_today()).label("effective")
    # Se pide una fila más que el máximo: así se sabe si se supera sin contar aparte.
    rows = (
        await session.execute(
            select(Invoice, effective, Category.name.label("category_name"))
            .outerjoin(Category, Category.id == Invoice.category_id)
            .where(*conditions)
            .order_by(Invoice.issue_date.asc().nulls_last(), Invoice.created_at, Invoice.id)
            .limit(MAX_EXPORT_ROWS + 1)
        )
    ).all()
    if len(rows) > MAX_EXPORT_ROWS:
        raise ExportTooLargeError()

    invoice_ids = [row.Invoice.id for row in rows]
    taxes: dict[uuid.UUID, list[ExportTax]] = {}
    if invoice_ids:
        tax_rows = await session.scalars(
            select(InvoiceTax)
            .where(InvoiceTax.organization_id == org_id, InvoiceTax.invoice_id.in_(invoice_ids))
            .order_by(InvoiceTax.invoice_id, InvoiceTax.position)
        )
        for t in tax_rows:
            taxes.setdefault(t.invoice_id, []).append(
                ExportTax(kind=t.kind, rate=t.rate, base=t.base, amount=t.amount)
            )

    invoices = tuple(
        ExportInvoice(
            id=inv.id,
            status=inv.status,
            payment_status=row.effective,
            invoice_number=inv.invoice_number,
            issue_date=inv.issue_date,
            due_date=inv.due_date,
            paid_at=inv.paid_at,
            supplier_name=inv.supplier_name,
            supplier_tax_id=inv.supplier_tax_id,
            category=row.category_name,
            subtotal=inv.subtotal,
            tax_total=inv.tax_total,
            withholding_total=inv.withholding_total,
            total=inv.total,
            currency=inv.currency,
            tags=tuple(inv.tags or ()),
            notes=inv.notes,
            created_at=inv.created_at,
            taxes=tuple(taxes.get(inv.id, ())),
        )
        for row in rows
        for inv in (row.Invoice,)
    )
    organization = await session.scalar(select(Organization.name).where(Organization.id == org_id))
    now = datetime.now(MADRID)
    meta = ExportMeta(
        organization=organization or "",
        generated_at=now,
        filters=await _describe(session, org_id, f),
        invoices=invoices,
    )
    # Generar un Excel o PDF grande cuesta segundos de CPU: en un hilo, para no
    # bloquear el bucle de eventos (y con él al resto de peticiones del API).
    content = await asyncio.to_thread(render, fmt, meta)

    # Quién exportó qué y cuándo (los datos salen de la aplicación).
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        action="invoices.exported",
        entity_type="organization",
        entity_id=org_id,
        organization_id=org_id,
        changes={"format": fmt, "count": len(invoices), "filters": dict(meta.filters)},
    )
    await session.commit()

    return ExportFile(
        content=content,
        media_type=MEDIA_TYPES[fmt],
        filename=filename(fmt, now),
        count=len(invoices),
    )
