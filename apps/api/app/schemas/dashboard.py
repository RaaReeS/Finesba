"""Esquemas del dashboard. Los importes salen como texto ("1234.56"), nunca como float."""

import uuid
from datetime import date

from pydantic import BaseModel

from app.schemas.invoices import MoneyOut

# Supuesto declarado del «ahorro de tiempo estimado»: segundos que cuesta teclear y
# comprobar a mano un dato de una factura. No se mide: se muestra como estimación.
SECONDS_PER_FIELD = 8


class Period(BaseModel):
    date_from: date
    date_to: date


class AmountCount(BaseModel):
    count: int
    amount: MoneyOut  # solo facturas en euros


class MonthSpend(BaseModel):
    month: str  # "2026-12"
    total: MoneyOut
    previous_month: str
    previous_total: MoneyOut


class TimeSaved(BaseModel):
    fields_kept: int  # datos leídos automáticamente y confirmados sin cambiar
    invoices: int  # facturas confirmadas que tenían lectura automática
    seconds_per_field: int
    minutes: int


class Kpis(BaseModel):
    spend: MoneyOut  # periodo, confirmadas en euros
    month: MonthSpend  # mes en curso y anterior (sin el filtro de fechas)
    processed: int  # lectura terminada: pendientes de revisión, confirmadas y fallidas
    pending_review: int
    validated: int
    pending_payment: AmountCount
    overdue: AmountCount
    paid: AmountCount
    vat: MoneyOut  # IVA soportado de las confirmadas en euros
    igic: MoneyOut
    suppliers_active: int  # con facturas confirmadas en el periodo
    suppliers_total: int
    time_saved: TimeSaved


class MonthPoint(BaseModel):
    month: str
    total: MoneyOut
    count: int


class Slice(BaseModel):
    id: uuid.UUID | None  # None = «sin categoría» / «sin proveedor» / «resto»
    name: str
    color: str | None = None
    total: MoneyOut
    count: int
    other: bool = False  # agrupa el resto (fuera del top)


class ComparisonRow(BaseModel):
    id: uuid.UUID | None
    name: str
    current: MoneyOut
    previous: MoneyOut


class Comparison(BaseModel):
    month: str
    previous_month: str
    rows: list[ComparisonRow]
    current_total: MoneyOut
    previous_total: MoneyOut


class StatusCount(BaseModel):
    status: str
    count: int


class UpcomingDue(BaseModel):
    id: uuid.UUID
    supplier_name: str | None
    invoice_number: str | None
    due_date: date
    total: MoneyOut
    currency: str
    overdue: bool


class Dashboard(BaseModel):
    period: Period
    today: date
    kpis: Kpis
    monthly: list[MonthPoint]
    by_category: list[Slice]
    by_supplier: list[Slice]
    comparison: Comparison
    statuses: list[StatusCount]
    upcoming: list[UpcomingDue]
    other_currencies: int  # confirmadas en otra moneda: no se suman a los importes
    total_invoices: int  # en los filtros (para distinguir «sin datos» de «sin resultados»)
