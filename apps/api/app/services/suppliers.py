"""Proveedores: listado con estadísticas, ficha, alta, edición y baja.

Los proveedores se crean solos al confirmar facturas (`services.invoices`);
aquí también se pueden crear y editar a mano. Las estadísticas solo cuentan
facturas confirmadas y nunca suman importes de monedas distintas.
"""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.security import AuthUser
from app.db.models import Category, Invoice, Supplier
from app.domain.tax_ids import normalize_tax_id
from app.schemas.management import (
    CategoryRef,
    SortOrder,
    SupplierDetail,
    SupplierIn,
    SupplierListItem,
    SupplierPage,
    SupplierPatch,
    SupplierSort,
)
from app.services import audit
from app.services.documents import _active_org
from app.services.invoice_management import _escape_like
from app.services.invoices import _can_write, _check_category

EDITABLE_FIELDS = ("name", "tax_id", "iban", "email", "phone", "address", "notes")


class SupplierExistsError(ConflictError):
    code = "supplier_exists"
    message = "Ya tienes un proveedor con ese NIF/CIF."


class SupplierModifiedError(ConflictError):
    code = "supplier_modified"
    message = "El proveedor ha cambiado desde que lo abriste. Recarga la página."


def _stats_subquery(org_id: uuid.UUID) -> Any:
    validated = Invoice.status == "validated"
    return (
        select(
            Invoice.supplier_id.label("supplier_id"),
            func.count().label("invoice_count"),
            func.count().filter(validated).label("validated_count"),
            func.sum(Invoice.total)
            .filter(and_(validated, Invoice.currency == "EUR"))
            .label("total_eur"),
            func.bool_or(and_(validated, Invoice.currency != "EUR")).label("other_currencies"),
            func.max(Invoice.issue_date).filter(validated).label("last_issue_date"),
        )
        .where(Invoice.organization_id == org_id, Invoice.supplier_id.is_not(None))
        .group_by(Invoice.supplier_id)
        .subquery()
    )


def _stats(row: Any) -> dict[str, Any]:
    return {
        "invoice_count": row.invoice_count or 0,
        "validated_count": row.validated_count or 0,
        "total_validated_eur": row.total_eur,
        "has_other_currencies": bool(row.other_currencies),
        "last_issue_date": row.last_issue_date,
    }


def _category(row: Any) -> CategoryRef | None:
    if row.cat_id is None:
        return None
    return CategoryRef(id=row.cat_id, name=row.cat_name, color=row.cat_color)


def _select(org_id: uuid.UUID) -> Any:
    stats = _stats_subquery(org_id)
    return (
        select(
            Supplier,
            stats.c.invoice_count,
            stats.c.validated_count,
            stats.c.total_eur,
            stats.c.other_currencies,
            stats.c.last_issue_date,
            Category.id.label("cat_id"),
            Category.name.label("cat_name"),
            Category.color.label("cat_color"),
        )
        .outerjoin(stats, stats.c.supplier_id == Supplier.id)
        .outerjoin(Category, Category.id == Supplier.default_category_id)
        .where(Supplier.organization_id == org_id)
    ), stats


async def list_suppliers(
    session: AsyncSession,
    user: AuthUser,
    *,
    q: str | None,
    sort: SupplierSort,
    order: SortOrder,
    limit: int,
    offset: int,
) -> SupplierPage:
    org_id = await _active_org(session, user, write=False)
    conditions: list[ColumnElement[bool]] = [Supplier.organization_id == org_id]
    if q:
        pattern = f"%{_escape_like(q)}%"
        conditions.append(
            or_(
                Supplier.name.ilike(pattern, escape="\\"),
                Supplier.normalized_tax_id.ilike(
                    f"%{_escape_like(normalize_tax_id(q))}%", escape="\\"
                ),
            )
        )
    total = await session.scalar(select(func.count()).select_from(Supplier).where(*conditions))
    query, stats = _select(org_id)
    column: Any = {
        "name": func.lower(Supplier.name),
        "invoices": func.coalesce(stats.c.validated_count, 0),
        "spend": stats.c.total_eur,
        "last_invoice": stats.c.last_issue_date,
    }[sort]
    direction = column.asc() if order == "asc" else column.desc()
    rows = await session.execute(
        query.where(*conditions[1:])
        .order_by(direction.nulls_last(), func.lower(Supplier.name), Supplier.id)
        .limit(limit)
        .offset(offset)
    )
    items = [
        SupplierListItem(
            id=row.Supplier.id,
            name=row.Supplier.name,
            tax_id=row.Supplier.tax_id,
            iban_last4=row.Supplier.iban[-4:] if row.Supplier.iban else None,
            default_category=_category(row),
            **_stats(row),
        )
        for row in rows
    ]
    return SupplierPage(items=items, total=total or 0, limit=limit, offset=offset)


async def _detail(
    session: AsyncSession, org_id: uuid.UUID, supplier_id: uuid.UUID
) -> SupplierDetail:
    query, _ = _select(org_id)
    row = (await session.execute(query.where(Supplier.id == supplier_id))).first()
    if row is None:
        raise NotFoundError("El proveedor no existe.")
    s = row.Supplier
    return SupplierDetail(
        id=s.id,
        name=s.name,
        tax_id=s.tax_id,
        iban=s.iban,
        email=s.email,
        phone=s.phone,
        address=s.address,
        notes=s.notes,
        default_category=_category(row),
        created_at=s.created_at,
        updated_at=s.updated_at,
        can_write=await _can_write(session, org_id),
        **_stats(row),
    )


async def get_supplier(
    session: AsyncSession, user: AuthUser, supplier_id: uuid.UUID
) -> SupplierDetail:
    org_id = await _active_org(session, user, write=False)
    return await _detail(session, org_id, supplier_id)


async def _ensure_unique_tax_id(
    session: AsyncSession, org_id: uuid.UUID, tax_id: str | None, exclude: uuid.UUID | None = None
) -> None:
    if not tax_id:
        return
    query = select(Supplier.id).where(
        Supplier.organization_id == org_id, Supplier.normalized_tax_id == tax_id.upper()
    )
    if exclude is not None:
        query = query.where(Supplier.id != exclude)
    existing = await session.scalar(query)
    if existing is not None:
        raise SupplierExistsError(details=[{"supplier_id": str(existing)}])


async def create_supplier(
    session: AsyncSession, user: AuthUser, body: SupplierIn
) -> SupplierDetail:
    org_id = await _active_org(session, user, write=True)
    await _ensure_unique_tax_id(session, org_id, body.tax_id)
    await _check_category(session, org_id, body.default_category_id)
    supplier = Supplier(
        organization_id=org_id,
        **{name: getattr(body, name) for name in EDITABLE_FIELDS},
        default_category_id=body.default_category_id,
    )
    session.add(supplier)
    await session.flush()
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="supplier.created",
        entity_type="supplier",
        entity_id=supplier.id,
    )
    await session.commit()
    return await _detail(session, org_id, supplier.id)


async def update_supplier(
    session: AsyncSession, user: AuthUser, supplier_id: uuid.UUID, body: SupplierPatch
) -> SupplierDetail:
    org_id = await _active_org(session, user, write=True)
    supplier = await session.scalar(
        select(Supplier)
        .where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
        .with_for_update()
    )
    if supplier is None:
        raise NotFoundError("El proveedor no existe.")
    if supplier.updated_at != body.expected_updated_at:
        raise SupplierModifiedError()
    sent = body.model_fields_set - {"expected_updated_at"}
    if "tax_id" in sent:
        await _ensure_unique_tax_id(session, org_id, body.tax_id, exclude=supplier.id)
    if "default_category_id" in sent:
        await _check_category(session, org_id, body.default_category_id)
    changed = [
        name
        for name in (*EDITABLE_FIELDS, "default_category_id")
        if name in sent and getattr(supplier, name) != getattr(body, name)
    ]
    for name in changed:
        setattr(supplier, name, getattr(body, name))
    if changed:
        # Sin valores: solo qué cambió. Un cambio de IBAN queda registrado con nombre propio.
        audit.record(
            session,
            actor_id=uuid.UUID(user.id),
            organization_id=org_id,
            action="supplier.iban_changed" if "iban" in changed else "supplier.updated",
            entity_type="supplier",
            entity_id=supplier.id,
            changes={"fields": changed},
        )
    await session.commit()
    return await _detail(session, org_id, supplier.id)


async def delete_supplier(session: AsyncSession, user: AuthUser, supplier_id: uuid.UUID) -> None:
    """Las facturas se conservan: mantienen el nombre y NIF impresos, sin vínculo."""
    org_id = await _active_org(session, user, write=True)
    supplier = await session.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
    )
    if supplier is None:
        raise NotFoundError("El proveedor no existe.")
    await session.delete(supplier)
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="supplier.deleted",
        entity_type="supplier",
        entity_id=supplier_id,
    )
    await session.commit()
