"""Indicadores y series del dashboard, calculados en PostgreSQL.

Reglas que se aplican en todo el módulo:

- Los **importes** solo cuentan facturas **confirmadas** y en **euros**: una factura
  sin revisar puede tener mal el total, y sumar monedas distintas sin un tipo de
  cambio fiable daría una cifra falsa (se informa de cuántas quedan fuera).
- La **fecha** de una factura es la de emisión; si aún no la tiene (sin revisar o
  ilegible), la del día en que se subió (hora de Madrid).
- «Hoy» es la fecha de Madrid (`local_today`), igual que para los vencimientos.
"""

import operator
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import reduce
from typing import Any, Literal

from sqlalchemy import ColumnElement, Date, and_, case, cast, func, not_, or_, select
from sqlalchemy.dialects.postgresql import JSONB, distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import AuthUser
from app.db.models import (
    INVOICE_STATUSES,
    AuditLog,
    Category,
    ExtractionRecord,
    Invoice,
    InvoiceTax,
    Supplier,
)
from app.domain.dates import local_today
from app.schemas.dashboard import (
    SECONDS_PER_FIELD,
    AmountCount,
    Comparison,
    ComparisonRow,
    Dashboard,
    Kpis,
    MonthPoint,
    MonthSpend,
    Period,
    Slice,
    StatusCount,
    TimeSaved,
    UpcomingDue,
)
from app.services.documents import _active_org
from app.services.invoices import SCALAR_FIELDS

MAX_RANGE_DAYS = 366 * 5
TOP_CATEGORIES = 8
TOP_SUPPLIERS = 8
TOP_COMPARISON = 6
UPCOMING_DAYS = 30
UPCOMING_LIMIT = 8
ZERO = Decimal("0.00")


class InvalidPeriodError(AppError):
    status_code = 422
    code = "invalid_period"
    message = (
        "El periodo no es válido: la fecha inicial debe ser anterior a la final "
        "y abarcar como máximo 5 años."
    )


@dataclass(frozen=True)
class DashboardFilters:
    date_from: date | None = None
    date_to: date | None = None
    supplier_id: uuid.UUID | None = None
    category: uuid.UUID | Literal["none"] | None = None
    statuses: tuple[str, ...] = ()


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, months: int) -> date:
    index = d.year * 12 + d.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def default_period(today: date) -> tuple[date, date]:
    """Últimos 12 meses completos, incluido el actual."""
    start = _add_months(_month_start(today), -11)
    end = _add_months(_month_start(today), 1) - timedelta(days=1)
    return start, end


def _invoice_day() -> ColumnElement[date]:
    uploaded = cast(func.timezone("Europe/Madrid", Invoice.created_at), Date)
    return func.coalesce(Invoice.issue_date, uploaded)


def _scope(org_id: uuid.UUID, f: DashboardFilters) -> list[ColumnElement[bool]]:
    """Filtros comunes salvo el de fechas (proveedor, categoría, estado)."""
    conditions: list[ColumnElement[bool]] = [Invoice.organization_id == org_id]
    if f.supplier_id is not None:
        conditions.append(Invoice.supplier_id == f.supplier_id)
    if f.category == "none":
        conditions.append(Invoice.category_id.is_(None))
    elif f.category is not None:
        conditions.append(Invoice.category_id == f.category)
    if f.statuses:
        conditions.append(Invoice.status.in_(f.statuses))
    return conditions


def _spend() -> list[ColumnElement[bool]]:
    return [Invoice.status == "validated", Invoice.currency == "EUR"]


def _amount(value: Decimal | None) -> Decimal:
    return value if value is not None else ZERO


def _fold(rows: list[Slice], top: int, other_name: str) -> list[Slice]:
    """Deja los `top` mayores y agrupa el resto en una sola porción."""
    if len(rows) <= top:
        return rows
    head, tail = rows[: top - 1], rows[top - 1 :]
    rest = Slice(
        id=None,
        name=other_name,
        total=sum((_amount(r.total) for r in tail), ZERO),
        count=sum(r.count for r in tail),
        other=True,
    )
    return [*head, rest]


async def dashboard(session: AsyncSession, user: AuthUser, f: DashboardFilters) -> Dashboard:
    org_id = await _active_org(session, user, write=False)
    today = local_today()
    default_from, default_to = default_period(today)
    end = f.date_to or default_to
    if f.date_from is not None:
        start = f.date_from
    elif f.date_to is not None:  # solo «hasta»: los 12 meses que terminan ahí
        start = _add_months(_month_start(end), -11)
    else:
        start = default_from
    if start > end or (end - start).days > MAX_RANGE_DAYS:
        raise InvalidPeriodError()

    scope = _scope(org_id, f)
    day = _invoice_day()
    in_period = [*scope, day >= start, day <= end]
    spend_in_period = [*in_period, *_spend()]

    # -- recuentos por estado ----------------------------------------------------
    status_rows = await session.execute(
        select(Invoice.status, func.count()).where(*in_period).group_by(Invoice.status)
    )
    by_status: dict[str, int] = {s: n for s, n in status_rows.all()}
    total_invoices = sum(by_status.values())

    # -- gasto, pagos y otras monedas ---------------------------------------------
    overdue_cond = and_(
        Invoice.payment_status == "pending",
        Invoice.due_date.is_not(None),
        Invoice.due_date < today,
    )
    pending_cond = and_(
        Invoice.payment_status == "pending",
        or_(Invoice.due_date.is_(None), Invoice.due_date >= today),
    )
    paid_cond = Invoice.payment_status == "paid"
    eur = Invoice.currency == "EUR"

    def counted(cond: ColumnElement[bool]) -> Any:
        return func.count().filter(cond)

    def summed(cond: ColumnElement[bool]) -> Any:
        return func.coalesce(func.sum(Invoice.total).filter(and_(cond, eur)), 0)

    money = (
        await session.execute(
            select(
                summed(Invoice.total.is_not(None)),
                counted(pending_cond),
                summed(pending_cond),
                counted(overdue_cond),
                summed(overdue_cond),
                counted(paid_cond),
                summed(paid_cond),
                func.count().filter(~eur),
                func.count(func.distinct(Invoice.supplier_id)),
            ).where(*in_period, Invoice.status == "validated")
        )
    ).one()

    # -- mes en curso frente al anterior (sin el filtro de fechas) ----------------
    this_month = _month_start(today)
    prev_month = _add_months(this_month, -1)
    next_month = _add_months(this_month, 1)
    month_rows = await session.execute(
        select(
            func.coalesce(func.sum(Invoice.total).filter(Invoice.issue_date >= this_month), 0),
            func.coalesce(func.sum(Invoice.total).filter(Invoice.issue_date < this_month), 0),
        ).where(
            *scope,
            *_spend(),
            Invoice.issue_date >= prev_month,
            Invoice.issue_date < next_month,
        )
    )
    month_total, prev_total = month_rows.one()

    # -- impuestos soportados -----------------------------------------------------
    tax_rows = await session.execute(
        select(InvoiceTax.kind, func.coalesce(func.sum(InvoiceTax.amount), 0))
        .join(
            Invoice,
            and_(
                Invoice.id == InvoiceTax.invoice_id,
                Invoice.organization_id == InvoiceTax.organization_id,
            ),
        )
        .where(*spend_in_period, InvoiceTax.kind.in_(("iva", "igic")))
        .group_by(InvoiceTax.kind)
    )
    taxes: dict[str, Decimal] = {k: v for k, v in tax_rows.all()}

    suppliers_total = await session.scalar(
        select(func.count()).select_from(Supplier).where(Supplier.organization_id == org_id)
    )

    # -- ahorro de tiempo estimado ------------------------------------------------
    time_saved = await _time_saved(session, in_period)

    # -- evolución mensual --------------------------------------------------------
    month_col = func.date_trunc("month", Invoice.issue_date)
    monthly_rows = await session.execute(
        select(month_col, func.sum(Invoice.total), func.count())
        .where(*spend_in_period)
        .group_by(month_col)
    )
    by_month = {_month_key(m.date()): (t, n) for m, t, n in monthly_rows.all()}
    monthly: list[MonthPoint] = []
    cursor = _month_start(start)
    while cursor <= end:
        total, count = by_month.get(_month_key(cursor), (ZERO, 0))
        monthly.append(MonthPoint(month=_month_key(cursor), total=_amount(total), count=count))
        cursor = _add_months(cursor, 1)

    # -- por categoría y por proveedor --------------------------------------------
    category_rows = await session.execute(
        select(Category.id, Category.name, Category.color, func.sum(Invoice.total), func.count())
        .select_from(Invoice)
        .outerjoin(Category, Category.id == Invoice.category_id)
        .where(*spend_in_period)
        .group_by(Category.id, Category.name, Category.color)
        .order_by(func.sum(Invoice.total).desc().nulls_last(), Category.name)
    )
    by_category = _fold(
        [
            Slice(id=cid, name=name or "Sin categoría", color=color, total=_amount(t), count=n)
            for cid, name, color, t, n in category_rows.all()
        ],
        TOP_CATEGORIES,
        "Otras categorías",
    )

    supplier_name = func.coalesce(Supplier.name, Invoice.supplier_name, "Sin proveedor")
    supplier_rows = await session.execute(
        select(Invoice.supplier_id, supplier_name, func.sum(Invoice.total), func.count())
        .select_from(Invoice)
        .outerjoin(Supplier, Supplier.id == Invoice.supplier_id)
        .where(*spend_in_period)
        .group_by(Invoice.supplier_id, supplier_name)
        .order_by(func.sum(Invoice.total).desc().nulls_last(), supplier_name)
    )
    by_supplier = _fold(
        [
            Slice(id=sid, name=name, total=_amount(t), count=n)
            for sid, name, t, n in supplier_rows.all()
        ],
        TOP_SUPPLIERS,
        "Resto de proveedores",
    )

    comparison = await _comparison(session, scope, _month_start(end))

    # -- próximos vencimientos (no dependen del periodo ni del estado) ------------
    upcoming_filters = DashboardFilters(supplier_id=f.supplier_id, category=f.category)
    upcoming_scope = _scope(org_id, upcoming_filters)
    upcoming_rows = await session.execute(
        select(Invoice)
        .where(
            *upcoming_scope,
            Invoice.status == "validated",
            Invoice.payment_status == "pending",
            Invoice.due_date.is_not(None),
            Invoice.due_date <= today + timedelta(days=UPCOMING_DAYS),
        )
        .order_by(Invoice.due_date, Invoice.id)
        .limit(UPCOMING_LIMIT)
    )
    upcoming = [
        UpcomingDue(
            id=inv.id,
            supplier_name=inv.supplier_name,
            invoice_number=inv.invoice_number,
            due_date=inv.due_date,
            total=inv.total,
            currency=inv.currency,
            overdue=inv.due_date < today,
        )
        for inv in upcoming_rows.scalars()
        if inv.due_date is not None
    ]

    processed = sum(by_status.get(s, 0) for s in ("needs_review", "validated", "failed"))
    return Dashboard(
        period=Period(date_from=start, date_to=end),
        today=today,
        kpis=Kpis(
            spend=_amount(money[0]),
            month=MonthSpend(
                month=_month_key(this_month),
                total=_amount(month_total),
                previous_month=_month_key(prev_month),
                previous_total=_amount(prev_total),
            ),
            processed=processed,
            pending_review=by_status.get("needs_review", 0),
            validated=by_status.get("validated", 0),
            pending_payment=AmountCount(count=money[1], amount=_amount(money[2])),
            overdue=AmountCount(count=money[3], amount=_amount(money[4])),
            paid=AmountCount(count=money[5], amount=_amount(money[6])),
            vat=taxes.get("iva", ZERO),
            igic=taxes.get("igic", ZERO),
            suppliers_active=money[8],
            suppliers_total=suppliers_total or 0,
            time_saved=time_saved,
        ),
        monthly=monthly,
        by_category=by_category,
        by_supplier=by_supplier,
        comparison=comparison,
        statuses=[StatusCount(status=s, count=by_status.get(s, 0)) for s in INVOICE_STATUSES],
        upcoming=upcoming,
        other_currencies=money[7],
        total_invoices=total_invoices,
    )


async def _comparison(
    session: AsyncSession, scope: list[ColumnElement[bool]], month: date
) -> Comparison:
    """Último mes del periodo frente al anterior, por categoría."""
    previous = _add_months(month, -1)
    after = _add_months(month, 1)
    current_sum = func.coalesce(func.sum(Invoice.total).filter(Invoice.issue_date >= month), 0)
    previous_sum = func.coalesce(func.sum(Invoice.total).filter(Invoice.issue_date < month), 0)
    rows = (
        await session.execute(
            select(Category.id, Category.name, current_sum, previous_sum)
            .select_from(Invoice)
            .outerjoin(Category, Category.id == Invoice.category_id)
            .where(*scope, *_spend(), Invoice.issue_date >= previous, Invoice.issue_date < after)
            .group_by(Category.id, Category.name)
            .order_by((current_sum + previous_sum).desc(), Category.name)
        )
    ).all()
    items = [
        ComparisonRow(id=cid, name=name or "Sin categoría", current=cur, previous=prev)
        for cid, name, cur, prev in rows
    ]
    if len(items) > TOP_COMPARISON:
        head, tail = items[: TOP_COMPARISON - 1], items[TOP_COMPARISON - 1 :]
        items = [
            *head,
            ComparisonRow(
                id=None,
                name="Otras categorías",
                current=sum((_amount(r.current) for r in tail), ZERO),
                previous=sum((_amount(r.previous) for r in tail), ZERO),
            ),
        ]
    return Comparison(
        month=_month_key(month),
        previous_month=_month_key(previous),
        rows=items,
        current_total=sum((_amount(r.current) for r in items), ZERO),
        previous_total=sum((_amount(r.previous) for r in items), ZERO),
    )


async def _time_saved(session: AsyncSession, in_period: list[ColumnElement[bool]]) -> TimeSaved:
    """Datos que la lectura automática encontró y la persona confirmó sin cambiarlos.

    Por cada factura confirmada del periodo se toma su última extracción y su última
    confirmación (auditoría, que guarda los nombres de los campos corregidos). Se
    cuenta un dato por cada campo leído (no nulo) que no aparece como corregido.
    """
    extraction = (
        select(ExtractionRecord.document_id, ExtractionRecord.data)
        .ext(distinct_on(ExtractionRecord.document_id))
        .order_by(ExtractionRecord.document_id, ExtractionRecord.created_at.desc())
        .subquery()
    )
    validation = (
        select(AuditLog.entity_id, AuditLog.changes)
        .where(AuditLog.action == "invoice.validated", AuditLog.entity_type == "invoice")
        .ext(distinct_on(AuditLog.entity_id))
        .order_by(AuditLog.entity_id, AuditLog.created_at.desc(), AuditLog.id.desc())
        .subquery()
    )
    edited = func.coalesce(validation.c.changes.op("->")("edited_fields"), cast("[]", JSONB))
    kept = reduce(
        operator.add,
        (
            case(
                (
                    and_(
                        extraction.c.data.op("->>")(name).is_not(None),
                        not_(edited.op("?", is_comparison=True)(name)),
                    ),
                    1,
                ),
                else_=0,
            )
            for name in SCALAR_FIELDS
        ),
    )
    row = (
        await session.execute(
            select(func.coalesce(func.sum(kept), 0), func.count())
            .select_from(Invoice)
            .join(extraction, extraction.c.document_id == Invoice.document_id)
            # Sin confirmación auditada no se sabe qué se corrigió: no se cuenta.
            .join(validation, validation.c.entity_id == Invoice.id)
            .where(*in_period, Invoice.status == "validated")
        )
    ).one()
    fields_kept = int(row[0])
    return TimeSaved(
        fields_kept=fields_kept,
        invoices=int(row[1]),
        seconds_per_field=SECONDS_PER_FIELD,
        minutes=round(fields_kept * SECONDS_PER_FIELD / 60),
    )
