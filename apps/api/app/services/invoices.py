"""Revisión y confirmación de facturas.

Flujo: el worker deja un borrador (`needs_review`). La persona lo revisa junto al
documento, lo corrige y lo confirma (`validated`). Solo las facturas confirmadas
cuentan para el panel, los informes y las exportaciones.

Reglas que se aplican aquí (en el servidor, aunque la web también las muestre):
- Se valida con `app.domain.validation` sobre los valores enviados, nunca sobre
  los que calcule el navegador.
- Con errores no se puede confirmar; los avisos hay que reconocerlos.
- Control de concurrencia optimista con `updated_at`: si otra persona (o el
  worker) ha cambiado la factura desde que se abrió, se rechaza con 409.
- Una factura confirmada no se edita: primero hay que reabrirla.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import AuthUser
from app.db.models import (
    Category,
    Document,
    ExtractionRecord,
    Invoice,
    InvoiceTax,
    ProcessingJob,
    Supplier,
    ValidationAlert,
)
from app.domain.dates import local_today
from app.domain.iban import is_valid_iban
from app.domain.validation import (
    Alert,
    DuplicateCandidate,
    InvoiceValues,
    TaxValues,
    ValidationContext,
    blocking,
    needs_acknowledgement,
    validate_invoice,
)
from app.schemas.invoices import (
    AlertOut,
    DocumentRef,
    EvidenceOut,
    ExtractionOut,
    FieldsOut,
    InvoiceCounts,
    InvoiceDetail,
    InvoiceDraftIn,
    InvoiceMeta,
    InvoiceValidateIn,
    TaxLineOut,
)
from app.services import audit
from app.services.documents import _active_org

EDITABLE = ("needs_review", "failed")
SCALAR_FIELDS = (
    "invoice_number", "issue_date", "due_date", "supplier_name", "supplier_tax_id",
    "supplier_iban", "customer_name", "customer_tax_id", "currency", "subtotal",
    "tax_total", "withholding_total", "total",
)  # fmt: skip


class InvoiceModifiedError(ConflictError):
    code = "invoice_modified"
    message = (
        "La factura ha cambiado desde que la abriste. Recarga la página para ver la última versión."
    )


class InvoiceNotEditableError(ConflictError):
    code = "invoice_not_editable"
    message = "Esta factura no se puede editar en su estado actual."


class InvoiceHasErrorsError(AppError):
    status_code = 422
    code = "invoice_has_errors"
    message = "Corrige los errores señalados antes de confirmar."


class WarningsNotAcknowledgedError(ConflictError):
    code = "warnings_not_acknowledged"
    message = "Revisa los avisos y marca que los has comprobado antes de confirmar."


class InvalidCategoryError(AppError):
    status_code = 422
    code = "invalid_category"
    message = "La categoría no existe."


# -- lectura -----------------------------------------------------------------
async def _get_invoice(
    session: AsyncSession, org_id: uuid.UUID, invoice_id: uuid.UUID, *, lock: bool = False
) -> Invoice:
    query = select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == org_id)
    if lock:
        query = query.with_for_update()
    invoice = await session.scalar(query)
    if invoice is None:
        raise NotFoundError("La factura no existe.")
    return invoice


async def _taxes(session: AsyncSession, invoice: Invoice) -> list[InvoiceTax]:
    rows = await session.scalars(
        select(InvoiceTax)
        .where(
            InvoiceTax.invoice_id == invoice.id,
            InvoiceTax.organization_id == invoice.organization_id,
        )
        .order_by(InvoiceTax.position, InvoiceTax.created_at)
    )
    return list(rows)


def _values(invoice: Invoice, taxes: list[InvoiceTax]) -> InvoiceValues:
    return InvoiceValues(
        **{name: getattr(invoice, name) for name in SCALAR_FIELDS},
        taxes=tuple(TaxValues(t.kind, t.rate, t.base, t.amount) for t in taxes),
    )


def _draft_values(draft: InvoiceDraftIn) -> InvoiceValues:
    return InvoiceValues(
        **{name: getattr(draft, name) for name in SCALAR_FIELDS},
        taxes=tuple(TaxValues(t.kind, t.rate, t.base, t.amount) for t in draft.taxes),
    )


async def build_context(
    session: AsyncSession, org_id: uuid.UUID, invoice_id: uuid.UUID, values: InvoiceValues
) -> ValidationContext:
    """Datos de la organización que necesitan las comprobaciones (duplicados, IBAN)."""
    duplicates: tuple[DuplicateCandidate, ...] = ()
    if values.invoice_number and (values.supplier_tax_id or values.supplier_name):
        same_supplier = (
            func.upper(func.regexp_replace(Invoice.supplier_tax_id, "[^A-Za-z0-9]", "", "g"))
            == values.supplier_tax_id.upper()
            if values.supplier_tax_id
            else func.lower(Invoice.supplier_name) == (values.supplier_name or "").lower()
        )
        rows = await session.execute(
            select(Invoice.id, Invoice.status, Invoice.issue_date)
            .where(
                Invoice.organization_id == org_id,
                Invoice.id != invoice_id,
                Invoice.status.in_(("needs_review", "validated")),
                func.upper(func.trim(Invoice.invoice_number))
                == values.invoice_number.strip().upper(),
                same_supplier,
            )
            .order_by(Invoice.status.desc(), Invoice.created_at)
            .limit(5)
        )
        duplicates = tuple(DuplicateCandidate(str(r.id), r.status, r.issue_date) for r in rows)
    known_iban = None
    if values.supplier_tax_id:
        known_iban = await session.scalar(
            select(Supplier.iban).where(
                Supplier.organization_id == org_id,
                Supplier.normalized_tax_id == values.supplier_tax_id.upper(),
            )
        )
    return ValidationContext(
        today=local_today(), duplicates=duplicates, known_supplier_iban=known_iban
    )


async def compute_alerts(
    session: AsyncSession, org_id: uuid.UUID, invoice_id: uuid.UUID, values: InvoiceValues
) -> list[Alert]:
    return validate_invoice(values, await build_context(session, org_id, invoice_id, values))


async def store_alerts(
    session: AsyncSession,
    org_id: uuid.UUID,
    invoice_id: uuid.UUID,
    alerts: list[Alert],
    *,
    resolved_by: uuid.UUID | None = None,
) -> None:
    """Sustituye las alertas abiertas. Al confirmar se guardan como reconocidas."""
    await session.execute(
        delete(ValidationAlert).where(
            ValidationAlert.invoice_id == invoice_id,
            ValidationAlert.organization_id == org_id,
            ValidationAlert.resolved_at.is_(None),
        )
    )
    now = datetime.now(UTC) if resolved_by else None
    session.add_all(
        ValidationAlert(
            organization_id=org_id,
            invoice_id=invoice_id,
            code=a.code,
            severity=a.severity,
            field=a.field,
            message=a.message,
            details=a.details,
            resolved_at=now,
            resolved_by=resolved_by,
        )
        for a in alerts
    )


def _alerts_out(alerts: list[Alert]) -> list[AlertOut]:
    order = {"error": 0, "warning": 1, "info": 2}
    return [
        AlertOut(
            code=a.code, severity=a.severity, message=a.message, field=a.field, details=a.details
        )
        for a in sorted(alerts, key=lambda a: order[a.severity])
    ]


async def _can_write(session: AsyncSession, org_id: uuid.UUID) -> bool:
    return bool(await session.scalar(text("select private.can_write(:org)"), {"org": org_id}))


async def get_detail(session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID) -> InvoiceDetail:
    org_id = await _active_org(session, user, write=False)
    invoice = await _get_invoice(session, org_id, invoice_id)
    return await _detail(session, org_id, invoice)


async def _detail(session: AsyncSession, org_id: uuid.UUID, invoice: Invoice) -> InvoiceDetail:
    taxes = await _taxes(session, invoice)
    document = None
    extraction = None
    error = None
    if invoice.document_id is not None:
        doc = await session.scalar(
            select(Document).where(
                Document.id == invoice.document_id, Document.organization_id == org_id
            )
        )
        if doc is not None:
            document = DocumentRef(
                id=doc.id,
                original_filename=doc.original_filename,
                mime_type=doc.mime_type,
                page_count=doc.page_count or 1,
            )
        record = await session.scalar(
            select(ExtractionRecord)
            .where(
                ExtractionRecord.document_id == invoice.document_id,
                ExtractionRecord.organization_id == org_id,
            )
            .order_by(ExtractionRecord.created_at.desc())
            .limit(1)
        )
        if record is not None:
            extraction = ExtractionOut(
                provider=record.provider,
                model=record.model,
                requested_provider=record.requested_provider,
                fallback_reason=record.fallback_reason,
                text_source=record.text_source,
                created_at=record.created_at,
                values=record.data,
                evidence={k: EvidenceOut(**v) for k, v in record.evidence.items()},
            )
        if invoice.status == "failed":
            error = await session.scalar(
                select(ProcessingJob.error_message)
                .where(
                    ProcessingJob.document_id == invoice.document_id,
                    ProcessingJob.organization_id == org_id,
                )
                .order_by(ProcessingJob.created_at.desc())
                .limit(1)
            )
    can_write = await _can_write(session, org_id)
    values = _values(invoice, taxes)
    alerts = (
        await compute_alerts(session, org_id, invoice.id, values)
        if invoice.status
        in (
            *EDITABLE,
            "validated",
        )
        else []
    )
    return InvoiceDetail(
        id=invoice.id,
        status=invoice.status,
        updated_at=invoice.updated_at,
        validated_at=invoice.validated_at,
        supplier_id=invoice.supplier_id,
        document=document,
        fields=FieldsOut(
            **{name: getattr(invoice, name) for name in SCALAR_FIELDS},
            category_id=invoice.category_id,
            taxes=[
                TaxLineOut(kind=t.kind, rate=t.rate, base=t.base, amount=t.amount) for t in taxes
            ],
        ),
        extraction=extraction,
        alerts=_alerts_out(alerts),
        meta=meta_of(invoice),
        can_edit=invoice.status in EDITABLE and can_write,
        can_write=can_write,
        processing_error=error,
    )


def effective_payment_status(invoice: Invoice) -> Literal["pending", "paid", "overdue"]:
    if invoice.payment_status == "paid":
        return "paid"
    if invoice.due_date is not None and invoice.due_date < local_today():
        return "overdue"
    return "pending"


def meta_of(invoice: Invoice) -> InvoiceMeta:
    return InvoiceMeta(
        tags=list(invoice.tags or []),
        notes=invoice.notes,
        payment_status="paid" if invoice.payment_status == "paid" else "pending",
        effective_payment_status=effective_payment_status(invoice),
        paid_at=invoice.paid_at,
    )


async def check(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, draft: InvoiceDraftIn
) -> list[AlertOut]:
    """Comprueba unos valores sin guardarlos (validación en vivo del formulario)."""
    org_id = await _active_org(session, user, write=False)
    await _get_invoice(session, org_id, invoice_id)
    return _alerts_out(await compute_alerts(session, org_id, invoice_id, _draft_values(draft)))


# -- escritura -----------------------------------------------------------------
async def _load_for_edit(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, expected: datetime
) -> tuple[uuid.UUID, Invoice]:
    org_id = await _active_org(session, user, write=True)
    invoice = await _get_invoice(session, org_id, invoice_id, lock=True)
    if invoice.updated_at != expected:
        raise InvoiceModifiedError()
    if invoice.status not in EDITABLE:
        message = {
            "validated": "La factura ya está confirmada. Reábrela para editarla.",
            "processing": "La factura se está procesando. Espera a que termine.",
            "pending_processing": "La factura está en cola. Espera a que termine de procesarse.",
        }.get(invoice.status)
        raise InvoiceNotEditableError(message)
    return org_id, invoice


async def _check_category(
    session: AsyncSession, org_id: uuid.UUID, category_id: uuid.UUID | None
) -> None:
    if category_id is None:
        return
    exists = await session.scalar(
        select(Category.id).where(
            Category.id == category_id,
            or_(Category.organization_id.is_(None), Category.organization_id == org_id),
        )
    )
    if exists is None:
        raise InvalidCategoryError()


async def _apply(session: AsyncSession, invoice: Invoice, draft: InvoiceDraftIn) -> None:
    for name in SCALAR_FIELDS:
        setattr(invoice, name, getattr(draft, name))
    invoice.category_id = draft.category_id
    await session.execute(
        delete(InvoiceTax).where(
            InvoiceTax.invoice_id == invoice.id,
            InvoiceTax.organization_id == invoice.organization_id,
        )
    )
    # La tabla exige la cuota; una línea sin cuota no se puede guardar ni en borrador.
    session.add_all(
        InvoiceTax(
            organization_id=invoice.organization_id,
            invoice_id=invoice.id,
            position=i,
            kind=t.kind,
            rate=t.rate,
            base=t.base,
            amount=t.amount,
        )
        for i, t in enumerate(draft.taxes)
        if t.amount is not None
    )


def _edited_fields(extracted: dict[str, Any] | None, draft: InvoiceDraftIn) -> list[str]:
    """Nombres (nunca valores) de los campos que la persona cambió respecto a lo leído."""
    if extracted is None:
        return []
    edited = []
    for name in SCALAR_FIELDS:
        before = extracted.get(name)
        after = getattr(draft, name)
        if isinstance(after, Decimal):
            changed = before is None or Decimal(str(before)) != after
        elif isinstance(after, date):
            changed = before != after.isoformat()
        else:
            changed = (before or None) != (after or None)
        if changed and not (name == "currency" and before is None and after == "EUR"):
            edited.append(name)

    def line(kind: object, *amounts: object) -> tuple[object, ...]:
        return (kind, *(None if v is None else Decimal(str(v)) for v in amounts))

    before_taxes = sorted(
        (
            line(t["kind"], t.get("rate"), t.get("base"), t.get("amount"))
            for t in extracted.get("taxes", [])
        ),
        key=repr,
    )
    after_taxes = sorted((line(t.kind, t.rate, t.base, t.amount) for t in draft.taxes), key=repr)
    if before_taxes != after_taxes:
        edited.append("taxes")
    return edited


async def save_draft(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, draft: InvoiceDraftIn
) -> InvoiceDetail:
    org_id, invoice = await _load_for_edit(session, user, invoice_id, draft.expected_updated_at)
    await _check_category(session, org_id, draft.category_id)
    await _apply(session, invoice, draft)
    # Un documento fallido rellenado a mano pasa a estar pendiente de revisión.
    invoice.status = "needs_review"
    await session.flush()
    await store_alerts(
        session,
        org_id,
        invoice.id,
        await compute_alerts(session, org_id, invoice.id, _draft_values(draft)),
    )
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="invoice.draft_saved",
        entity_type="invoice",
        entity_id=invoice.id,
    )
    await session.commit()
    await session.refresh(invoice)
    return await _detail(session, org_id, invoice)


async def _link_supplier(
    session: AsyncSession, org_id: uuid.UUID, invoice: Invoice, category_id: uuid.UUID | None
) -> Supplier:
    """Busca el proveedor por NIF (o por nombre si no hay NIF) y lo crea si no existe."""
    name = invoice.supplier_name or ""
    tax_id = invoice.supplier_tax_id
    if tax_id:
        query = select(Supplier).where(
            Supplier.organization_id == org_id, Supplier.normalized_tax_id == tax_id.upper()
        )
    else:
        query = select(Supplier).where(
            Supplier.organization_id == org_id,
            Supplier.tax_id.is_(None),
            func.lower(Supplier.name) == name.lower(),
        )
    supplier = await session.scalar(query.limit(1))
    iban = (
        invoice.supplier_iban
        if invoice.supplier_iban and is_valid_iban(invoice.supplier_iban)
        else None
    )
    if supplier is None:
        supplier = Supplier(
            organization_id=org_id,
            name=name,
            tax_id=tax_id,
            iban=iban,
            default_category_id=category_id,
        )
        session.add(supplier)
        await session.flush()
        return supplier
    # Solo se completan datos que falten; nunca se sobrescribe un IBAN conocido
    # (un cambio de IBAN se señala como aviso, no se acepta en silencio).
    if supplier.iban is None and iban is not None:
        supplier.iban = iban
    if supplier.default_category_id is None and category_id is not None:
        supplier.default_category_id = category_id
    return supplier


async def validate(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, draft: InvoiceValidateIn
) -> InvoiceDetail:
    user_id = uuid.UUID(user.id)
    org_id, invoice = await _load_for_edit(session, user, invoice_id, draft.expected_updated_at)
    await _check_category(session, org_id, draft.category_id)
    alerts = await compute_alerts(session, org_id, invoice.id, _draft_values(draft))
    if errors := blocking(alerts):
        raise InvoiceHasErrorsError(details=[a.model_dump() for a in _alerts_out(errors)])
    warnings = needs_acknowledgement(alerts)
    if warnings and not draft.acknowledge_warnings:
        raise WarningsNotAcknowledgedError(details=[a.model_dump() for a in _alerts_out(warnings)])

    extracted = await session.scalar(
        select(ExtractionRecord.data)
        .where(
            ExtractionRecord.document_id == invoice.document_id,
            ExtractionRecord.organization_id == org_id,
        )
        .order_by(ExtractionRecord.created_at.desc())
        .limit(1)
    )
    await _apply(session, invoice, draft)
    supplier = await _link_supplier(session, org_id, invoice, draft.category_id)
    invoice.supplier_id = supplier.id
    if invoice.category_id is None:
        invoice.category_id = supplier.default_category_id
    invoice.status = "validated"
    invoice.validated_at = datetime.now(UTC)
    invoice.validated_by = user_id
    await session.flush()
    await store_alerts(session, org_id, invoice.id, alerts, resolved_by=user_id)
    audit.record(
        session,
        actor_id=user_id,
        organization_id=org_id,
        action="invoice.validated",
        entity_type="invoice",
        entity_id=invoice.id,
        changes={
            "edited_fields": _edited_fields(extracted, draft),
            "acknowledged_warnings": [a.code for a in warnings],
        },
    )
    await session.commit()
    await session.refresh(invoice)
    return await _detail(session, org_id, invoice)


async def reopen(
    session: AsyncSession, user: AuthUser, invoice_id: uuid.UUID, expected: datetime
) -> InvoiceDetail:
    org_id = await _active_org(session, user, write=True)
    invoice = await _get_invoice(session, org_id, invoice_id, lock=True)
    if invoice.updated_at != expected:
        raise InvoiceModifiedError()
    if invoice.status != "validated":
        raise InvoiceNotEditableError("Solo se pueden reabrir facturas confirmadas.")
    invoice.status = "needs_review"
    invoice.validated_at = None
    invoice.validated_by = None
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="invoice.reopened",
        entity_type="invoice",
        entity_id=invoice.id,
    )
    await session.commit()
    await session.refresh(invoice)
    return await _detail(session, org_id, invoice)


# -- resúmenes -------------------------------------------------------------------
async def counts(session: AsyncSession, user: AuthUser) -> InvoiceCounts:
    org_id = await _active_org(session, user, write=False)
    rows = await session.execute(
        select(Invoice.status, func.count())
        .where(Invoice.organization_id == org_id)
        .group_by(Invoice.status)
    )
    by_status: dict[str, int] = {status: n for status, n in rows.all()}
    next_id = await session.scalar(
        select(Invoice.id)
        .where(Invoice.organization_id == org_id, Invoice.status == "needs_review")
        .order_by(Invoice.created_at, Invoice.id)
        .limit(1)
    )
    return InvoiceCounts(
        pending_processing=by_status.get("pending_processing", 0),
        processing=by_status.get("processing", 0),
        failed=by_status.get("failed", 0),
        needs_review=by_status.get("needs_review", 0),
        validated=by_status.get("validated", 0),
        next_review_id=next_id,
    )
