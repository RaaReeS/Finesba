"""Endpoints de revisión y confirmación de facturas."""

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, UserSession
from app.schemas.invoices import (
    CategoryOut,
    CheckOut,
    InvoiceCounts,
    InvoiceDetail,
    InvoiceDraftIn,
    InvoiceValidateIn,
    ReopenIn,
)
from app.services import invoices

router = APIRouter(prefix="/v1", tags=["facturas"])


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


@router.get("/categories", summary="Categorías disponibles (comunes y propias)")
async def categories(user: CurrentUser, session: UserSession) -> list[CategoryOut]:
    return await invoices.list_categories(session, user)
