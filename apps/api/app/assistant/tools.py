"""Funciones del asistente: consultas fijas, parametrizadas y limitadas a la organización.

El asistente no puede hacer nada más que esto: no hay SQL generado por un modelo.
Cada respuesta incluye las facturas de las que sale («referencias») y el periodo.

Reglas de los importes, las mismas que el dashboard: solo facturas **confirmadas**
y en **euros**, por fecha de emisión. Las de otras monedas se avisan sin sumarse.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.periods import Period, month_period, named_period
from app.db.models import Category, Invoice, InvoiceTax
from app.domain.money import format_money

ToolName = Literal[
    "spend",
    "pending_payments",
    "due_soon",
    "top_suppliers",
    "vat",
    "spend_change",
    "needs_review",
]
TOOLS: tuple[ToolName, ...] = (
    "spend",
    "pending_payments",
    "due_soon",
    "top_suppliers",
    "vat",
    "spend_change",
    "needs_review",
)
# Periodo por defecto de cada función cuando la pregunta no indica ninguno.
DEFAULT_PERIOD: dict[ToolName, str | None] = {
    "spend": "this_month",
    "pending_payments": None,
    "due_soon": "this_week",
    "top_suppliers": "this_year",
    "vat": "this_year",
    "spend_change": "this_month",
    "needs_review": None,
}
MAX_REFERENCES = 10


@dataclass(frozen=True)
class Reference:
    invoice_id: uuid.UUID
    supplier_name: str | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    total: Decimal | None
    currency: str


@dataclass(frozen=True)
class Figure:
    label: str
    value: str


@dataclass
class ToolAnswer:
    text: str
    period: Period | None
    figures: list[Figure] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    total_references: int = 0  # cuántas facturas hay en total (se muestran MAX_REFERENCES)


def default_period(tool: ToolName, today: date) -> Period | None:
    kind = DEFAULT_PERIOD[tool]
    return named_period(kind, today) if kind else None  # type: ignore[arg-type]


def _ref(inv: Invoice) -> Reference:
    return Reference(
        invoice_id=inv.id,
        supplier_name=inv.supplier_name,
        invoice_number=inv.invoice_number,
        issue_date=inv.issue_date,
        due_date=inv.due_date,
        total=inv.total,
        currency=inv.currency,
    )


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _confirmed(org_id: uuid.UUID, period: Period | None) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [
        Invoice.organization_id == org_id,
        Invoice.status == "validated",
    ]
    if period:
        conditions += [Invoice.issue_date >= period.start, Invoice.issue_date <= period.end]
    return conditions


async def _other_currencies(
    session: AsyncSession, org_id: uuid.UUID, period: Period | None
) -> list[str]:
    count = await session.scalar(
        select(func.count()).where(*_confirmed(org_id, period), Invoice.currency != "EUR")
    )
    if not count:
        return []
    return [
        f"{_plural(count, 'factura', 'facturas')} en otras monedas no se suman (no se convierten)."
    ]


async def spend(
    session: AsyncSession, org_id: uuid.UUID, period: Period, today: date
) -> ToolAnswer:
    eur = [*_confirmed(org_id, period), Invoice.currency == "EUR"]
    total, count = (
        await session.execute(
            select(func.coalesce(func.sum(Invoice.total), 0), func.count()).where(*eur)
        )
    ).one()
    top = await session.scalars(
        select(Invoice)
        .where(*eur)
        .order_by(Invoice.total.desc().nulls_last(), Invoice.id)
        .limit(MAX_REFERENCES)
    )
    text = (
        f"En {period.label} has gastado {format_money(total)} en "
        f"{_plural(count, 'factura confirmada', 'facturas confirmadas')}."
        if count
        else f"No tienes facturas confirmadas en euros en {period.label}."
    )
    return ToolAnswer(
        text=text,
        period=period,
        figures=[Figure("Gasto", format_money(total)), Figure("Facturas", str(count))],
        references=[_ref(i) for i in top],
        notes=await _other_currencies(session, org_id, period),
        total_references=count,
    )


def _unpaid(org_id: uuid.UUID) -> list[ColumnElement[bool]]:
    return [*_confirmed(org_id, None), Invoice.payment_status == "pending"]


async def pending_payments(
    session: AsyncSession, org_id: uuid.UUID, period: Period | None, today: date
) -> ToolAnswer:
    overdue = and_(Invoice.due_date.is_not(None), Invoice.due_date < today)
    eur = Invoice.currency == "EUR"
    row = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Invoice.total).filter(eur), 0),
                func.count().filter(overdue),
                func.coalesce(func.sum(Invoice.total).filter(overdue, eur), 0),
            ).where(*_unpaid(org_id))
        )
    ).one()
    count, amount, late, late_amount = row
    invoices = await session.scalars(
        select(Invoice)
        .where(*_unpaid(org_id))
        .order_by(Invoice.due_date.asc().nulls_last(), Invoice.id)
        .limit(MAX_REFERENCES)
    )
    if not count:
        text = "No tienes facturas confirmadas pendientes de pago."
    else:
        text = (
            f"Tienes {_plural(count, 'factura pendiente', 'facturas pendientes')} de pago "
            f"por {format_money(amount)}"
        )
        text += (
            f"; {_plural(late, 'está vencida', 'están vencidas')} ({format_money(late_amount)})."
            if late
            else ". Ninguna está vencida."
        )
    notes = ["Solo cuentan las facturas confirmadas; los importes, solo en euros."]
    return ToolAnswer(
        text=text,
        period=None,
        figures=[
            Figure("Pendientes", str(count)),
            Figure("Importe pendiente", format_money(amount)),
            Figure("Vencidas", str(late)),
        ],
        references=[_ref(i) for i in invoices],
        notes=notes,
        total_references=count,
    )


async def due_soon(
    session: AsyncSession, org_id: uuid.UUID, period: Period, today: date
) -> ToolAnswer:
    # «Vencen» mira hacia delante: si el periodo incluye hoy, empieza hoy.
    # Las ya vencidas se ven en «pendientes de pago».
    start = max(period.start, today) if period.contains(today) else period.start
    notes = ["Las ya vencidas aparecen al preguntar por los pagos pendientes."]
    conditions = [
        *_unpaid(org_id),
        Invoice.due_date >= start,
        Invoice.due_date <= period.end,
    ]
    count, amount = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Invoice.total).filter(Invoice.currency == "EUR"), 0),
            ).where(*conditions)
        )
    ).one()
    invoices = await session.scalars(
        select(Invoice)
        .where(*conditions)
        .order_by(Invoice.due_date, Invoice.id)
        .limit(MAX_REFERENCES)
    )
    text = (
        f"En {period.label} vence{'' if count == 1 else 'n'} "
        f"{_plural(count, 'factura sin pagar', 'facturas sin pagar')} por {format_money(amount)}."
        if count
        else f"No vence ninguna factura sin pagar en {period.label}."
    )
    return ToolAnswer(
        text=text,
        period=period,
        figures=[Figure("Facturas", str(count)), Figure("Importe", format_money(amount))],
        references=[_ref(i) for i in invoices],
        notes=notes if period.contains(today) else [],
        total_references=count,
    )


async def top_suppliers(
    session: AsyncSession, org_id: uuid.UUID, period: Period, today: date
) -> ToolAnswer:
    eur = [*_confirmed(org_id, period), Invoice.currency == "EUR"]
    name = func.coalesce(Invoice.supplier_name, "Sin proveedor")
    rows = (
        await session.execute(
            select(
                Invoice.supplier_id,
                func.min(name).label("name"),
                func.sum(Invoice.total).label("total"),
                func.count().label("invoices"),
            )
            .where(*eur)
            .group_by(Invoice.supplier_id, func.lower(name))
            .order_by(func.sum(Invoice.total).desc().nulls_last())
            .limit(5)
        )
    ).all()
    if not rows:
        return ToolAnswer(
            text=f"No tienes facturas confirmadas en euros en {period.label}.",
            period=period,
            notes=await _other_currencies(session, org_id, period),
        )
    first = rows[0]
    supplier_filter = (
        Invoice.supplier_id == first.supplier_id
        if first.supplier_id
        else and_(Invoice.supplier_id.is_(None), func.lower(name) == first.name.lower())
    )
    invoices = await session.scalars(
        select(Invoice)
        .where(*eur, supplier_filter)
        .order_by(Invoice.total.desc().nulls_last(), Invoice.id)
        .limit(MAX_REFERENCES)
    )
    return ToolAnswer(
        text=(
            f"El proveedor con más gasto en {period.label} es {first.name}: "
            f"{format_money(first.total)} en {_plural(first.invoices, 'factura', 'facturas')}."
        ),
        period=period,
        figures=[
            Figure(
                f"{i}. {r.name}",
                f"{format_money(r.total)} · {_plural(r.invoices, 'factura', 'facturas')}",
            )
            for i, r in enumerate(rows, start=1)
        ],
        references=[_ref(i) for i in invoices],
        notes=await _other_currencies(session, org_id, period),
        total_references=first.invoices,
    )


async def vat(session: AsyncSession, org_id: uuid.UUID, period: Period, today: date) -> ToolAnswer:
    eur = [*_confirmed(org_id, period), Invoice.currency == "EUR"]
    rows = (
        await session.execute(
            select(
                InvoiceTax.kind, func.sum(InvoiceTax.amount), func.count(func.distinct(Invoice.id))
            )
            .join(
                Invoice,
                and_(
                    Invoice.id == InvoiceTax.invoice_id,
                    Invoice.organization_id == InvoiceTax.organization_id,
                ),
            )
            .where(*eur, InvoiceTax.kind.in_(("iva", "igic")))
            .group_by(InvoiceTax.kind)
        )
    ).all()
    sums = {kind: (amount, count) for kind, amount, count in rows}
    iva, iva_count = sums.get("iva", (Decimal(0), 0))
    invoices = await session.scalars(
        select(Invoice)
        .where(*eur, Invoice.id.in_(select(InvoiceTax.invoice_id).where(InvoiceTax.kind == "iva")))
        .order_by(Invoice.issue_date.desc(), Invoice.id)
        .limit(MAX_REFERENCES)
    )
    text = (
        f"Tienes registrados {format_money(iva)} de IVA soportado en {period.label}, "
        f"en {_plural(iva_count, 'factura confirmada', 'facturas confirmadas')}."
        if iva_count
        else f"No tienes IVA soportado registrado en facturas confirmadas de {period.label}."
    )
    figures = [Figure("IVA soportado", format_money(iva))]
    if "igic" in sums:
        figures.append(Figure("IGIC soportado", format_money(sums["igic"][0])))
        text += f" Además, {format_money(sums['igic'][0])} de IGIC."
    notes = [
        "Es la cuota registrada en las facturas confirmadas; "
        "no es un cálculo de lo que puedes deducir."
    ]
    return ToolAnswer(
        text=text,
        period=period,
        figures=figures,
        references=[_ref(i) for i in invoices],
        notes=notes + await _other_currencies(session, org_id, period),
        total_references=iva_count,
    )


async def spend_change(
    session: AsyncSession, org_id: uuid.UUID, period: Period, today: date
) -> ToolAnswer:
    # Siempre por meses completos: el mes del periodo frente al anterior.
    current = month_period(period.end.year, period.end.month)
    before = current.start - timedelta(days=1)
    previous = month_period(before.year, before.month)
    category = func.coalesce(Category.name, "Sin categoría")

    async def by_category(p: Period) -> dict[str, Decimal]:
        rows = await session.execute(
            select(category, func.sum(Invoice.total))
            .select_from(Invoice)
            .outerjoin(Category, Category.id == Invoice.category_id)
            .where(*_confirmed(org_id, p), Invoice.currency == "EUR")
            .group_by(category)
        )
        return {name: total or Decimal(0) for name, total in rows}

    now, then = await by_category(current), await by_category(previous)
    changes = sorted(
        (
            (name, now.get(name, Decimal(0)) - then.get(name, Decimal(0)))
            for name in now.keys() | then.keys()
        ),
        key=lambda item: (-item[1], item[0]),
    )
    up = [(n, d) for n, d in changes if d > 0]
    total_now, total_then = sum(now.values(), Decimal(0)), sum(then.values(), Decimal(0))
    if up:
        listed = ", ".join(f"{n} (+{format_money(d)})" for n, d in up[:5])
        text = f"Respecto a {previous.label}, en {current.label} han subido: {listed}."
    else:
        text = (
            f"En {current.label} no ha subido el gasto de ninguna categoría "
            f"respecto a {previous.label}."
        )
    text += f" Total: {format_money(total_now)} frente a {format_money(total_then)}."
    up_names = [n for n, _ in up[:5]]
    refs: list[Reference] = []
    if up_names:
        invoices = await session.scalars(
            select(Invoice)
            .outerjoin(Category, Category.id == Invoice.category_id)
            .where(*_confirmed(org_id, current), Invoice.currency == "EUR", category.in_(up_names))
            .order_by(Invoice.total.desc().nulls_last(), Invoice.id)
            .limit(MAX_REFERENCES)
        )
        refs = [_ref(i) for i in invoices]
    return ToolAnswer(
        text=text,
        period=current,
        figures=[
            Figure(name, f"{'+' if diff > 0 else ''}{format_money(diff)}")
            for name, diff in changes[:8]
        ],
        references=refs,
        notes=await _other_currencies(session, org_id, current),
        total_references=len(refs),
    )


async def needs_review(
    session: AsyncSession, org_id: uuid.UUID, period: Period | None, today: date
) -> ToolAnswer:
    conditions = [Invoice.organization_id == org_id, Invoice.status == "needs_review"]
    count = await session.scalar(select(func.count()).where(*conditions)) or 0
    invoices = await session.scalars(
        select(Invoice)
        .where(*conditions)
        .order_by(Invoice.created_at, Invoice.id)
        .limit(MAX_REFERENCES)
    )
    text = (
        f"Tienes {_plural(count, 'factura pendiente', 'facturas pendientes')} de revisión."
        if count
        else "No tienes facturas pendientes de revisión."
    )
    return ToolAnswer(
        text=text,
        period=None,
        figures=[Figure("Por revisar", str(count))],
        references=[_ref(i) for i in invoices],
        total_references=count,
    )


async def run_tool(
    session: AsyncSession, org_id: uuid.UUID, tool: ToolName, period: Period | None, today: date
) -> ToolAnswer:
    period = period or default_period(tool, today)
    if tool == "spend" and period:
        return await spend(session, org_id, period, today)
    if tool == "pending_payments":
        return await pending_payments(session, org_id, period, today)
    if tool == "due_soon" and period:
        return await due_soon(session, org_id, period, today)
    if tool == "top_suppliers" and period:
        return await top_suppliers(session, org_id, period, today)
    if tool == "vat" and period:
        return await vat(session, org_id, period, today)
    if tool == "spend_change" and period:
        return await spend_change(session, org_id, period, today)
    return await needs_review(session, org_id, period, today)
