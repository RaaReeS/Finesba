"""Dashboard: indicadores y series calculados en la base de datos."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, UserSession
from app.schemas.dashboard import Dashboard
from app.schemas.documents import InvoiceStatus
from app.services.dashboard import DashboardFilters, dashboard

router = APIRouter(prefix="/v1", tags=["dashboard"])


@router.get("/dashboard", summary="Indicadores y gráficas del dashboard")
async def get_dashboard(
    user: CurrentUser,
    session: UserSession,
    date_from: date | None = None,
    date_to: date | None = None,
    supplier_id: uuid.UUID | None = None,
    category: Annotated[uuid.UUID | Literal["none"] | None, Query()] = None,
    status: Annotated[list[InvoiceStatus] | None, Query(max_length=5)] = None,
) -> Dashboard:
    """Importes: solo facturas confirmadas y en euros. Periodo por defecto: últimos 12 meses."""
    filters = DashboardFilters(
        date_from=date_from,
        date_to=date_to,
        supplier_id=supplier_id,
        category=category,
        statuses=tuple(status or ()),
    )
    return await dashboard(session, user, filters)
