"""Exportación de facturas: CSV, Excel, JSON e informe PDF."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import CurrentUser, UserSession, rate_limit
from app.exports.formats import MEDIA_TYPES, ExportFormat
from app.schemas.documents import InvoiceStatus
from app.schemas.management import PaymentFilter
from app.services.exports import ExportFilters, export_invoices

router = APIRouter(prefix="/v1", tags=["exports"])


@router.get(
    "/exports/invoices",
    summary="Exportar facturas",
    dependencies=[Depends(rate_limit("export"))],
    response_class=Response,
    responses={200: {"content": {media: {} for media in MEDIA_TYPES.values()}}},
)
async def export(
    user: CurrentUser,
    session: UserSession,
    format: ExportFormat,
    date_from: date | None = None,
    date_to: date | None = None,
    supplier_id: Annotated[list[uuid.UUID] | None, Query(max_length=200)] = None,
    category: Annotated[list[uuid.UUID | Literal["none"]] | None, Query(max_length=200)] = None,
    status: Annotated[list[InvoiceStatus] | None, Query(max_length=5)] = None,
    payment: PaymentFilter | None = None,
    id: Annotated[list[uuid.UUID] | None, Query(max_length=500)] = None,
) -> Response:
    """Fechas por fecha de emisión. Sin `status` se incluyen todos los estados.

    CSV (separador `;`, coma decimal, para Excel en español) y Excel protegidos
    contra la inyección de fórmulas. Máximo de facturas por exportación: ver
    `MAX_EXPORT_ROWS`; si se supera, 422 `export_too_large`.
    """
    result = await export_invoices(
        session,
        user,
        format,
        ExportFilters(
            date_from=date_from,
            date_to=date_to,
            supplier_ids=tuple(supplier_id or ()),
            categories=tuple(category or ()),
            statuses=tuple(status or ()),
            payment=payment,
            ids=tuple(id or ()),
        ),
    )
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{result.filename}"',
            "Cache-Control": "no-store",
            "X-Export-Count": str(result.count),
        },
    )
