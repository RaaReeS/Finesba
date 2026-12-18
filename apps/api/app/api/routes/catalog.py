"""Endpoints de proveedores y categorías."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, UserSession
from app.schemas.management import (
    CategoryDetail,
    CategoryIn,
    CategoryPatch,
    SortOrder,
    SupplierDetail,
    SupplierIn,
    SupplierPage,
    SupplierPatch,
    SupplierSort,
)
from app.services import categories, suppliers

router = APIRouter(prefix="/v1")


@router.get("/suppliers", summary="Proveedores con sus estadísticas", tags=["proveedores"])
async def list_suppliers(
    user: CurrentUser,
    session: UserSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: SupplierSort = "name",
    order: SortOrder = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> SupplierPage:
    return await suppliers.list_suppliers(
        session,
        user,
        q=" ".join(q.split()) or None if q else None,
        sort=sort,
        order=order,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/suppliers",
    status_code=status.HTTP_201_CREATED,
    summary="Dar de alta un proveedor",
    tags=["proveedores"],
)
async def create_supplier(
    body: SupplierIn, user: CurrentUser, session: UserSession
) -> SupplierDetail:
    return await suppliers.create_supplier(session, user, body)


@router.get("/suppliers/{supplier_id}", summary="Ficha del proveedor", tags=["proveedores"])
async def get_supplier(
    supplier_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> SupplierDetail:
    return await suppliers.get_supplier(session, user, supplier_id)


@router.patch("/suppliers/{supplier_id}", summary="Editar un proveedor", tags=["proveedores"])
async def update_supplier(
    supplier_id: uuid.UUID, body: SupplierPatch, user: CurrentUser, session: UserSession
) -> SupplierDetail:
    return await suppliers.update_supplier(session, user, supplier_id, body)


@router.delete(
    "/suppliers/{supplier_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un proveedor (sus facturas se conservan)",
    tags=["proveedores"],
)
async def delete_supplier(
    supplier_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> Response:
    await suppliers.delete_supplier(session, user, supplier_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/categories", summary="Categorías comunes y propias, con su uso", tags=["categorías"])
async def list_categories(user: CurrentUser, session: UserSession) -> list[CategoryDetail]:
    return await categories.list_categories(session, user)


@router.post(
    "/categories",
    status_code=status.HTTP_201_CREATED,
    summary="Crear una categoría",
    tags=["categorías"],
)
async def create_category(
    body: CategoryIn, user: CurrentUser, session: UserSession
) -> CategoryDetail:
    return await categories.create_category(session, user, body)


@router.patch("/categories/{category_id}", summary="Renombrar o recolorear", tags=["categorías"])
async def update_category(
    category_id: uuid.UUID, body: CategoryPatch, user: CurrentUser, session: UserSession
) -> CategoryDetail:
    return await categories.update_category(session, user, category_id, body)


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una categoría propia",
    tags=["categorías"],
)
async def delete_category(
    category_id: uuid.UUID, user: CurrentUser, session: UserSession
) -> Response:
    await categories.delete_category(session, user, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
