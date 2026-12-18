"""Categorías: las del sistema (comunes y de solo lectura) y las propias.

Borrar una categoría no borra nada más: sus facturas y proveedores se quedan
sin categoría (la base de datos pone el vínculo a null).
"""

import re
import unicodedata
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.security import AuthUser
from app.db.models import Category, Invoice, Supplier
from app.schemas.management import CategoryDetail, CategoryIn, CategoryPatch
from app.services import audit
from app.services.documents import _active_org


class CategoryExistsError(ConflictError):
    code = "category_exists"
    message = "Ya existe una categoría con ese nombre."


class SystemCategoryError(ConflictError):
    code = "category_is_system"
    message = "Las categorías comunes no se pueden modificar ni borrar. Crea una propia."


def slugify(name: str) -> str:
    """«Material de oficina» → «material-de-oficina» (sin tildes ni símbolos)."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:50].strip("-") or "categoria"


async def list_categories(session: AsyncSession, user: AuthUser) -> list[CategoryDetail]:
    org_id = await _active_org(session, user, write=False)
    invoices = (
        select(func.count())
        .where(Invoice.organization_id == org_id, Invoice.category_id == Category.id)
        .correlate(Category)
        .scalar_subquery()
    )
    suppliers = (
        select(func.count())
        .where(Supplier.organization_id == org_id, Supplier.default_category_id == Category.id)
        .correlate(Category)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(Category, invoices.label("invoices"), suppliers.label("suppliers"))
        .where(or_(Category.organization_id.is_(None), Category.organization_id == org_id))
        .order_by(func.lower(Category.name))
    )
    return [
        CategoryDetail(
            id=row.Category.id,
            name=row.Category.name,
            color=row.Category.color,
            is_system=row.Category.organization_id is None,
            invoice_count=row.invoices,
            supplier_count=row.suppliers,
        )
        for row in rows
    ]


async def _ensure_unique_name(
    session: AsyncSession, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None
) -> None:
    query = select(Category.id).where(
        or_(Category.organization_id.is_(None), Category.organization_id == org_id),
        func.lower(Category.name) == name.lower(),
    )
    if exclude is not None:
        query = query.where(Category.id != exclude)
    if await session.scalar(query) is not None:
        raise CategoryExistsError()


async def _unique_slug(session: AsyncSession, org_id: uuid.UUID, name: str) -> str:
    base = slugify(name)
    taken = set(
        await session.scalars(
            select(Category.slug).where(
                Category.organization_id == org_id, Category.slug.like(f"{base}%")
            )
        )
    )
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


async def _find(session: AsyncSession, org_id: uuid.UUID, category_id: uuid.UUID) -> Category:
    category = await session.scalar(
        select(Category).where(
            Category.id == category_id,
            or_(Category.organization_id.is_(None), Category.organization_id == org_id),
        )
    )
    if category is None:
        raise NotFoundError("La categoría no existe.")
    if category.organization_id is None:
        raise SystemCategoryError()
    return category


async def _out(session: AsyncSession, user: AuthUser, category_id: uuid.UUID) -> CategoryDetail:
    return next(c for c in await list_categories(session, user) if c.id == category_id)


async def create_category(
    session: AsyncSession, user: AuthUser, body: CategoryIn
) -> CategoryDetail:
    org_id = await _active_org(session, user, write=True)
    await _ensure_unique_name(session, org_id, body.name)
    category = Category(
        organization_id=org_id,
        name=body.name,
        slug=await _unique_slug(session, org_id, body.name),
        color=body.color,
    )
    session.add(category)
    await session.flush()
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="category.created",
        entity_type="category",
        entity_id=category.id,
    )
    await session.commit()
    return await _out(session, user, category.id)


async def update_category(
    session: AsyncSession, user: AuthUser, category_id: uuid.UUID, body: CategoryPatch
) -> CategoryDetail:
    org_id = await _active_org(session, user, write=True)
    category = await _find(session, org_id, category_id)
    sent = body.model_fields_set
    if "name" in sent:
        await _ensure_unique_name(session, org_id, body.name, exclude=category.id)
        category.name = body.name  # el slug no cambia: es un identificador estable
    if "color" in sent:
        category.color = body.color
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="category.updated",
        entity_type="category",
        entity_id=category.id,
        changes={"fields": sorted(sent)},
    )
    await session.commit()
    return await _out(session, user, category.id)


async def delete_category(session: AsyncSession, user: AuthUser, category_id: uuid.UUID) -> None:
    org_id = await _active_org(session, user, write=True)
    category = await _find(session, org_id, category_id)
    await session.delete(category)
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        organization_id=org_id,
        action="category.deleted",
        entity_type="category",
        entity_id=category_id,
    )
    await session.commit()
