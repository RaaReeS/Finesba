"""Endpoints de facturas: listado, revisión, confirmación y datos de organización."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, UserSession
from app.schemas.documents import InvoiceStatus
from app.schemas.invoices import (
    CheckOut,
    InvoiceCounts,
    InvoiceDetail,
    InvoiceDraftIn,
    InvoiceValidateIn,
    MoneyIn,
    ReopenIn,
)
from app.schemas.management import (
    BulkIn,
    BulkOut,
    HistoryEntry,
    InvoiceDetailsIn,
    InvoicePage,
    InvoiceSort,
    PaymentFilter,
    SortOrder,
    TagCount,
)
from app.services import invoice_management, invoices
from app.services.invoice_management import InvoiceFilters

router = APIRouter(prefix="/v1", tags=["facturas"])


@router.get("/invoices", summary="Listado de facturas con búsqueda, filtros y orden")
async def list_invoices(
    user: CurrentUser,
    session: UserSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[list[InvoiceStatus] | None, Query(max_length=5)] = None,
    payment: PaymentFilter | None = None,
    category: Annotated[uuid.UUID | Literal["none"] | None, Query()] = None,
    supplier_id: uuid.UUID | None = None,
    tag: Annotated[str | None, Query(max_length=30)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_total: Annotated[MoneyIn, Query()] = None,
    max_total: Annotated[MoneyIn, Query()] = None,
    sort: InvoiceSort = "created",
    order: SortOrder = "desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> InvoicePage:
    filters = InvoiceFilters(
        q=" ".join(q.split()) or None if q else None,
        statuses=tuple(status or ()),
        payment=payment,
        category=category,
        supplier_id=supplier_id,
        tag=tag.strip().lower() or None if tag else None,
        date_from=date_from,
        date_to=date_to,
        min_total=min_total,
        max_total=max_total,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )
    return await invoice_management.list_invoices(session, user, filters)


@router.get("/invoices/tags", summary="Etiquetas usadas y cuántas facturas tienen cada una")
async def invoice_tags(user: CurrentUser, session: UserSession) -> list[TagCount]:
    return await invoice_management.list_tags(session, user)


@router.post("/invoices/bulk", summary="Aplicar un cambio a varias facturas")
async def bulk_update(body: BulkIn, user: CurrentUser, session: UserSession) -> BulkOut:
    return await invoice_management.bulk_update(session, user, body)


@router.get("/invoices/counts", summary="Número de facturas por estado")
async def invoice_counts(user: CurrentUser, session: UserSession) -> InvoiceCounts:
    return await invoices.counts(session, user)


@router.get("/invoices/{invoice_id}", summary="Factura con lo extraído, evidencias y alertas")
async def get_invoice(
    invoice_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> InvoiceDetail:
    return await invoices.get_detail(session, user, invoice_id)


@router.post("/invoices/{invoice_id}/check", summary="Comprobar valores sin guardarlos")
async def check_invoice(
    invoice_id: uuid.UUID, draft: InvoiceDraftIn, user: CurrentUser, session: UserSession
) -> CheckOut:
    return CheckOut(alerts=await invoices.check(session, user, invoice_id, draft))


@router.put("/invoices/{invoice_id}", summary="Guardar el borrador")
async def save_invoice(
    invoice_id: uuid.UUID, draft: InvoiceDraftIn, user: CurrentUser, session: UserSession
) -> InvoiceDetail:
    return await invoices.save_draft(session, user, invoice_id, draft)


@router.post("/invoices/{invoice_id}/validate", summary="Confirmar la factura")
async def validate_invoice(
    invoice_id: uuid.UUID, draft: InvoiceValidateIn, user: CurrentUser, session: UserSession
) -> InvoiceDetail:
    return await invoices.validate(session, user, invoice_id, draft)


@router.post("/invoices/{invoice_id}/reopen", summary="Reabrir una factura confirmada")
async def reopen_invoice(
    invoice_id: uuid.UUID, body: ReopenIn, user: CurrentUser, session: UserSession
) -> InvoiceDetail:
    return await invoices.reopen(session, user, invoice_id, body.expected_updated_at)


@router.patch(
    "/invoices/{invoice_id}/details",
    summary="Etiquetas, notas, pago y categoría (también en facturas confirmadas)",
)
async def update_details(
    invoice_id: uuid.UUID, body: InvoiceDetailsIn, user: CurrentUser, session: UserSession
) -> InvoiceDetail:
    return await invoice_management.update_details(session, user, invoice_id, body)


@router.get("/invoices/{invoice_id}/history", summary="Historial de la factura")
async def invoice_history(
    invoice_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> list[HistoryEntry]:
    return await invoice_management.history(session, user, invoice_id)
